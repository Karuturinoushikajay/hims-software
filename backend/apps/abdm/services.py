"""ABDM/ABHA stubs — local verification artefacts until NHA sandbox credentials exist."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.abdm.models import AbdmConsent, AbdmConsentStatus, AbhaLink, AbhaLinkStatus
from apps.accounts.permissions import require_permission
from apps.audit.services import record_audit
from apps.common.exceptions import AppError
from apps.patients.models import Patient, PatientIdentifier


def link_payload(row: AbhaLink) -> dict:
    return {
        "id": str(row.id),
        "patient_id": str(row.patient_id),
        "uhid": row.patient.uhid,
        "abha_number": row.abha_number,
        "status": row.status,
        "verification_ref": row.verification_ref,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
        "remarks": row.remarks,
    }


def consent_payload(row: AbdmConsent) -> dict:
    return {
        "id": str(row.id),
        "patient_id": str(row.patient_id),
        "uhid": row.patient.uhid,
        "purpose": row.purpose,
        "status": row.status,
        "artefact_id": row.artefact_id,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "remarks": row.remarks,
    }


def _patient(facility, patient_id) -> Patient:
    try:
        return Patient.objects.get(id=patient_id, organization=facility.organization)
    except (Patient.DoesNotExist, ValueError) as exc:
        raise AppError("Patient not found.", code="not_found") from exc


@transaction.atomic
def link_abha(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "abdm.write")
    patient = _patient(facility, data.get("patient_id"))
    abha = str(data.get("abha_number") or "").strip().replace(" ", "")
    if len(abha) < 8:
        raise AppError("ABHA number looks invalid.", code="validation")
    # Stub verification — production would call ABDM gateway.
    ref = f"STUB-{uuid.uuid4().hex[:12].upper()}"
    row, _ = AbhaLink.objects.update_or_create(
        facility=facility,
        patient=patient,
        abha_number=abha,
        defaults={
            "status": AbhaLinkStatus.VERIFIED,
            "verification_ref": ref,
            "linked_by": actor,
            "verified_at": timezone.now(),
            "remarks": "Verified via local ABDM stub (no live NHA call).",
        },
    )
    PatientIdentifier.objects.update_or_create(
        patient=patient,
        kind=PatientIdentifier.Kind.ABHA,
        defaults={"value": abha},
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="abdm.abha.link",
        entity_type="AbhaLink",
        entity_id=str(row.id),
        after=link_payload(row),
        request=request,
    )
    return link_payload(row)


def list_links(facility, *, patient_id: str = "") -> list[dict]:
    qs = AbhaLink.objects.filter(facility=facility).select_related("patient")
    if patient_id:
        qs = qs.filter(patient_id=patient_id)
    return [link_payload(r) for r in qs[:100]]


@transaction.atomic
def request_consent(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "abdm.write")
    patient = _patient(facility, data.get("patient_id"))
    purpose = str(data.get("purpose") or "").strip() or "Care management"
    row = AbdmConsent.objects.create(
        facility=facility,
        patient=patient,
        purpose=purpose,
        status=AbdmConsentStatus.REQUESTED,
        artefact_id=f"CONSENT-{uuid.uuid4().hex[:10].upper()}",
        requested_by=actor,
        expires_at=timezone.now() + timedelta(days=30),
        remarks="Consent request recorded locally (ABDM sandbox stub).",
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="abdm.consent.request",
        entity_type="AbdmConsent",
        entity_id=str(row.id),
        after=consent_payload(row),
        request=request,
    )
    return consent_payload(row)


@transaction.atomic
def decide_consent(*, actor, facility, consent_id, data, request=None) -> dict:
    require_permission(actor, facility, "abdm.write")
    try:
        row = AbdmConsent.objects.select_related("patient").get(id=consent_id, facility=facility)
    except AbdmConsent.DoesNotExist as exc:
        raise AppError("Consent not found.", code="not_found") from exc
    decision = str(data.get("decision") or "").upper()
    if decision not in (AbdmConsentStatus.GRANTED, AbdmConsentStatus.DENIED, AbdmConsentStatus.REVOKED):
        raise AppError("decision must be GRANTED, DENIED, or REVOKED.", code="validation")
    row.status = decision
    row.decided_at = timezone.now()
    row.remarks = str(data.get("remarks") or row.remarks).strip()
    row.save(update_fields=["status", "decided_at", "remarks", "updated_at"])
    return consent_payload(row)


def list_consents(facility, *, patient_id: str = "") -> list[dict]:
    qs = AbdmConsent.objects.filter(facility=facility).select_related("patient")
    if patient_id:
        qs = qs.filter(patient_id=patient_id)
    return [consent_payload(r) for r in qs[:100]]
