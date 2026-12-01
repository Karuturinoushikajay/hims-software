"""Rule-based AI assists with mandatory human review before clinical apply."""

from __future__ import annotations

import re

from django.db import transaction
from django.utils import timezone

from apps.accounts.permissions import require_permission
from apps.ai_assist.models import AiSuggestion, SuggestionKind, SuggestionStatus
from apps.audit.services import record_audit
from apps.clinical.models import ClinicalNote, Diagnosis, IcdCode
from apps.common.exceptions import AppError
from apps.opd.models import Visit


def suggestion_payload(row: AiSuggestion) -> dict:
    return {
        "id": str(row.id),
        "visit_id": str(row.visit_id),
        "kind": row.kind,
        "status": row.status,
        "input_snapshot": row.input_snapshot,
        "suggestion": row.suggestion,
        "model_name": row.model_name,
        "requested_by": row.requested_by.get_username(),
        "reviewed_by": row.reviewed_by.get_username() if row.reviewed_by_id else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "review_notes": row.review_notes,
        "requires_human_review": row.status == SuggestionStatus.PENDING_REVIEW,
    }


def _visit(facility, visit_id) -> Visit:
    try:
        return Visit.objects.select_related("patient", "doctor").get(id=visit_id, facility=facility)
    except Visit.DoesNotExist as exc:
        raise AppError("Visit not found.", code="not_found") from exc


def _summarize_note(note: ClinicalNote | None) -> dict:
    if not note:
        return {
            "summary": "No clinical note on this visit yet.",
            "highlights": [],
        }
    parts = []
    highlights = []
    for label, text in (
        ("Complaints", note.complaints),
        ("History", note.history),
        ("Examination", note.examination),
        ("Advice", note.advice),
    ):
        text = (text or "").strip()
        if text:
            parts.append(f"{label}: {text}")
            first = re.split(r"[.\n]", text)[0].strip()
            if first:
                highlights.append(f"{label}: {first}")
    summary = " ".join(parts)
    if len(summary) > 480:
        summary = summary[:477] + "..."
    return {"summary": summary or "Note sections are empty.", "highlights": highlights[:6]}


def _suggest_icd(note: ClinicalNote | None, existing: list[Diagnosis]) -> dict:
    text = " ".join(
        [
            (note.complaints if note else ""),
            (note.history if note else ""),
            (note.examination if note else ""),
            " ".join(d.name for d in existing),
        ]
    ).lower()
    rules = [
        ("fever", "R50.9", "Fever, unspecified"),
        ("cough", "R05", "Cough"),
        ("diabetes", "E11.9", "Type 2 diabetes mellitus without complications"),
        ("hypertension", "I10", "Essential (primary) hypertension"),
        ("fracture", "T14.8", "Other injuries of unspecified body region"),
        ("pregnancy", "Z34.90", "Encounter for supervision of normal pregnancy, unspecified"),
        ("uri", "J06.9", "Acute upper respiratory infection, unspecified"),
        ("asthma", "J45.909", "Unspecified asthma, uncomplicated"),
    ]
    hits = []
    for keyword, code, name in rules:
        if keyword in text:
            icd = IcdCode.objects.filter(code=code, is_active=True).first()
            hits.append(
                {
                    "keyword": keyword,
                    "icd_code": code,
                    "icd_id": str(icd.id) if icd else None,
                    "name": icd.name if icd else name,
                    "confidence": 0.62,
                }
            )
    if not hits:
        fallback = IcdCode.objects.filter(is_active=True).order_by("code").first()
        if fallback:
            hits.append(
                {
                    "keyword": None,
                    "icd_code": fallback.code,
                    "icd_id": str(fallback.id),
                    "name": fallback.name,
                    "confidence": 0.2,
                }
            )
    return {"candidates": hits[:5], "disclaimer": "Suggestions require clinician review before apply."}


@transaction.atomic
def request_suggestion(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "ai.request")
    visit = _visit(facility, data.get("visit_id"))
    kind = str(data.get("kind") or "").upper()
    if kind not in SuggestionKind.values:
        raise AppError("kind must be NOTE_SUMMARY or ICD_CODING.", code="validation")
    note = ClinicalNote.objects.filter(visit=visit).first()
    diagnoses = list(Diagnosis.objects.filter(visit=visit))
    snapshot = {
        "visit_no": visit.visit_no,
        "patient": visit.patient.full_name,
        "has_note": bool(note),
        "diagnosis_count": len(diagnoses),
    }
    if kind == SuggestionKind.NOTE_SUMMARY:
        suggestion = _summarize_note(note)
    else:
        suggestion = _suggest_icd(note, diagnoses)
    row = AiSuggestion.objects.create(
        facility=facility,
        visit=visit,
        kind=kind,
        status=SuggestionStatus.PENDING_REVIEW,
        input_snapshot=snapshot,
        suggestion=suggestion,
        model_name="rules-v1",
        requested_by=actor,
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="ai.suggestion.request",
        entity_type="AiSuggestion",
        entity_id=str(row.id),
        after=suggestion_payload(row),
        request=request,
    )
    return suggestion_payload(row)


def list_suggestions(facility, *, visit_id: str = "", status: str = "") -> list[dict]:
    qs = AiSuggestion.objects.filter(facility=facility).select_related("requested_by", "reviewed_by")
    if visit_id:
        qs = qs.filter(visit_id=visit_id)
    if status:
        qs = qs.filter(status=status)
    return [suggestion_payload(r) for r in qs[:100]]


@transaction.atomic
def review_suggestion(*, actor, facility, suggestion_id, data, request=None) -> dict:
    require_permission(actor, facility, "ai.review")
    try:
        row = AiSuggestion.objects.select_related("visit", "requested_by", "reviewed_by").get(
            id=suggestion_id, facility=facility
        )
    except AiSuggestion.DoesNotExist as exc:
        raise AppError("Suggestion not found.", code="not_found") from exc
    if row.status != SuggestionStatus.PENDING_REVIEW:
        raise AppError("Suggestion already reviewed.", code="bad_status")
    decision = str(data.get("decision") or "").upper()
    if decision not in (SuggestionStatus.ACCEPTED, SuggestionStatus.REJECTED):
        raise AppError("decision must be ACCEPTED or REJECTED.", code="validation")
    apply_to_record = bool(data.get("apply"))
    if decision == SuggestionStatus.ACCEPTED and apply_to_record:
        if row.kind == SuggestionKind.ICD_CODING:
            for cand in (row.suggestion.get("candidates") or [])[:1]:
                icd = None
                if cand.get("icd_id"):
                    icd = IcdCode.objects.filter(id=cand["icd_id"]).first()
                Diagnosis.objects.create(
                    visit=row.visit,
                    icd_code=icd,
                    name=cand.get("name") or cand.get("icd_code") or "AI suggested diagnosis",
                    is_primary=not Diagnosis.objects.filter(visit=row.visit).exists(),
                )
        elif row.kind == SuggestionKind.NOTE_SUMMARY:
            note, _ = ClinicalNote.objects.get_or_create(
                visit=row.visit,
                defaults={
                    "facility": facility,
                    "doctor": row.visit.doctor,
                    "author": actor,
                },
            )
            summary = (row.suggestion.get("summary") or "").strip()
            if summary and "AI summary:" not in note.advice:
                note.advice = (note.advice + "\n\nAI summary (reviewed):\n" + summary).strip()
                note.save(update_fields=["advice", "updated_at"])
    elif decision == SuggestionStatus.ACCEPTED and not apply_to_record:
        # Accepted for record-keeping only; clinical apply is explicit.
        pass

    row.status = decision
    row.reviewed_by = actor
    row.reviewed_at = timezone.now()
    row.review_notes = str(data.get("notes") or "").strip()
    row.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"])
    record_audit(
        actor=actor,
        facility=facility,
        action="ai.suggestion.review",
        entity_type="AiSuggestion",
        entity_id=str(row.id),
        after={**suggestion_payload(row), "applied": apply_to_record and decision == SuggestionStatus.ACCEPTED},
        request=request,
    )
    return suggestion_payload(row)
