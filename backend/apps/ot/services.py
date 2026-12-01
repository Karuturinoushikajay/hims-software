"""OT scheduling and ICU chart entries."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.permissions import require_permission
from apps.audit.services import record_audit
from apps.billing.services import facility_today
from apps.common.exceptions import AppError
from apps.ipd.models import AdmissionStatus, IpAdmission
from apps.masters.models import Doctor, Procedure
from apps.numbering.models import DocumentType
from apps.numbering.services import allocate
from apps.ot.models import IcuChartEntry, OtCase, OtCaseStatus, OtTheatre
from apps.patients.models import Patient


def theatre_payload(row: OtTheatre) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "is_active": row.is_active,
    }


def case_payload(row: OtCase) -> dict:
    return {
        "id": str(row.id),
        "ot_no": row.ot_no,
        "theatre_id": str(row.theatre_id),
        "theatre_code": row.theatre.code,
        "patient_id": str(row.patient_id),
        "patient_name": row.patient.full_name,
        "uhid": row.patient.uhid,
        "admission_id": str(row.admission_id) if row.admission_id else None,
        "surgeon_id": str(row.surgeon_id),
        "surgeon_name": row.surgeon.name,
        "procedure_id": str(row.procedure_id) if row.procedure_id else None,
        "procedure_name": row.procedure_name or (row.procedure.name if row.procedure_id else ""),
        "scheduled_start": row.scheduled_start.isoformat(),
        "scheduled_end": row.scheduled_end.isoformat(),
        "status": row.status,
        "notes": row.notes,
    }


def icu_payload(row: IcuChartEntry) -> dict:
    return {
        "id": str(row.id),
        "admission_id": str(row.admission_id),
        "recorded_at": row.recorded_at.isoformat(),
        "recorded_by": row.recorded_by.get_username(),
        "pulse": row.pulse,
        "bp_systolic": row.bp_systolic,
        "bp_diastolic": row.bp_diastolic,
        "spo2": row.spo2,
        "temperature_c": str(row.temperature_c) if row.temperature_c is not None else None,
        "ventilator": row.ventilator,
        "notes": row.notes,
    }


def list_theatres(facility) -> list[dict]:
    return [
        theatre_payload(t)
        for t in OtTheatre.objects.filter(facility=facility, is_active=True)
    ]


def list_cases(facility, *, on_date: str = "") -> list[dict]:
    qs = OtCase.objects.filter(facility=facility).select_related(
        "theatre", "patient", "surgeon", "procedure"
    )
    if on_date:
        qs = qs.filter(scheduled_start__date=on_date)
    return [case_payload(c) for c in qs[:200]]


@transaction.atomic
def create_theatre(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "ot.write")
    code = str(data.get("code") or "").strip().upper()
    name = str(data.get("name") or "").strip()
    if not code or not name:
        raise AppError("code and name are required.", code="validation")
    row, _ = OtTheatre.objects.update_or_create(
        facility=facility, code=code, defaults={"name": name, "is_active": True}
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="ot.theatre.upsert",
        entity_type="OtTheatre",
        entity_id=str(row.id),
        after=theatre_payload(row),
        request=request,
    )
    return theatre_payload(row)


def _overlap(facility, theatre, start, end, *, exclude_id=None) -> bool:
    qs = OtCase.objects.filter(
        facility=facility,
        theatre=theatre,
        status__in=[OtCaseStatus.SCHEDULED, OtCaseStatus.IN_PROGRESS],
    ).filter(Q(scheduled_start__lt=end) & Q(scheduled_end__gt=start))
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()


@transaction.atomic
def schedule_case(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "ot.schedule")
    key = str(data.get("idempotency_key") or "").strip()
    if key:
        existing = OtCase.objects.filter(facility=facility, idempotency_key=key).first()
        if existing:
            return case_payload(existing)
    try:
        theatre = OtTheatre.objects.get(id=data.get("theatre_id"), facility=facility, is_active=True)
    except OtTheatre.DoesNotExist as exc:
        raise AppError("Theatre not found.", code="not_found") from exc
    try:
        patient = Patient.objects.get(id=data.get("patient_id"), organization=facility.organization)
    except (Patient.DoesNotExist, ValueError) as exc:
        raise AppError("Patient not found.", code="not_found") from exc
    try:
        surgeon = Doctor.objects.get(id=data.get("surgeon_id"), facility=facility, is_active=True)
    except Doctor.DoesNotExist as exc:
        raise AppError("Surgeon not found.", code="not_found") from exc
    start = parse_datetime(str(data.get("scheduled_start") or ""))
    end = parse_datetime(str(data.get("scheduled_end") or ""))
    if not start or not end or end <= start:
        raise AppError("Valid scheduled_start and scheduled_end are required.", code="validation")
    if timezone.is_naive(start):
        start = timezone.make_aware(start, timezone.get_current_timezone())
    if timezone.is_naive(end):
        end = timezone.make_aware(end, timezone.get_current_timezone())
    if _overlap(facility, theatre, start, end):
        raise AppError("Theatre already booked for that slot.", code="overlap")
    procedure = None
    procedure_name = str(data.get("procedure_name") or "").strip()
    if data.get("procedure_id"):
        try:
            procedure = Procedure.objects.get(id=data["procedure_id"], facility=facility)
            procedure_name = procedure_name or procedure.name
        except Procedure.DoesNotExist as exc:
            raise AppError("Procedure not found.", code="not_found") from exc
    admission = None
    if data.get("admission_id"):
        try:
            admission = IpAdmission.objects.get(
                id=data["admission_id"], facility=facility, patient=patient
            )
        except IpAdmission.DoesNotExist as exc:
            raise AppError("Admission not found.", code="not_found") from exc
    ot_no = allocate(document_type=DocumentType.OT, facility=facility, on_date=facility_today(facility))
    row = OtCase.objects.create(
        facility=facility,
        ot_no=ot_no,
        theatre=theatre,
        patient=patient,
        admission=admission,
        surgeon=surgeon,
        procedure=procedure,
        procedure_name=procedure_name,
        scheduled_start=start,
        scheduled_end=end,
        notes=str(data.get("notes") or "").strip(),
        created_by=actor,
        idempotency_key=key,
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="ot.case.schedule",
        entity_type="OtCase",
        entity_id=str(row.id),
        after=case_payload(row),
        request=request,
    )
    return case_payload(row)


@transaction.atomic
def update_case_status(*, actor, facility, case_id, data, request=None) -> dict:
    require_permission(actor, facility, "ot.schedule")
    try:
        row = OtCase.objects.select_related("theatre", "patient", "surgeon", "procedure").get(
            id=case_id, facility=facility
        )
    except OtCase.DoesNotExist as exc:
        raise AppError("OT case not found.", code="not_found") from exc
    status = str(data.get("status") or "").upper()
    if status not in OtCaseStatus.values:
        raise AppError("Invalid status.", code="bad_status")
    row.status = status
    if data.get("notes") is not None:
        row.notes = str(data.get("notes") or "").strip()
    row.save(update_fields=["status", "notes", "updated_at"])
    return case_payload(row)


@transaction.atomic
def add_icu_entry(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "ot.icu")
    try:
        admission = IpAdmission.objects.get(
            id=data.get("admission_id"), facility=facility, status=AdmissionStatus.ADMITTED
        )
    except IpAdmission.DoesNotExist as exc:
        raise AppError("Active admission not found.", code="not_found") from exc
    recorded_at = parse_datetime(str(data.get("recorded_at") or "")) or timezone.now()
    if timezone.is_naive(recorded_at):
        recorded_at = timezone.make_aware(recorded_at, timezone.get_current_timezone())
    row = IcuChartEntry.objects.create(
        facility=facility,
        admission=admission,
        recorded_at=recorded_at,
        recorded_by=actor,
        pulse=data.get("pulse") or None,
        bp_systolic=data.get("bp_systolic") or None,
        bp_diastolic=data.get("bp_diastolic") or None,
        spo2=data.get("spo2") or None,
        temperature_c=data.get("temperature_c") or None,
        ventilator=bool(data.get("ventilator")),
        notes=str(data.get("notes") or "").strip(),
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="ot.icu.chart",
        entity_type="IcuChartEntry",
        entity_id=str(row.id),
        after=icu_payload(row),
        request=request,
    )
    return icu_payload(row)


def list_icu(facility, admission_id) -> list[dict]:
    return [
        icu_payload(r)
        for r in IcuChartEntry.objects.filter(facility=facility, admission_id=admission_id)
        .select_related("recorded_by")[:200]
    ]


def seed_theatres(facility) -> None:
    for code, name in (("OT-1", "Main OT 1"), ("OT-2", "Main OT 2"), ("OT-MINOR", "Minor OT")):
        OtTheatre.objects.update_or_create(
            facility=facility, code=code, defaults={"name": name, "is_active": True}
        )
