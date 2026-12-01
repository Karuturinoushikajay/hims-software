"""Patient portal: JWT login and read-only clinical/billing snapshot."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from django.conf import settings

from apps.billing.models import Bill
from apps.common.exceptions import AppError, UnauthorizedError
from apps.laboratory.models import LabOrder
from apps.opd.models import Appointment, Visit
from apps.patients.models import Patient
from apps.radiology.models import RadiologyOrder


def _secret() -> str:
    return getattr(settings, "PORTAL_JWT_SECRET", None) or settings.SECRET_KEY


def issue_token(patient: Patient, *, facility_id: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(patient.id),
        "uhid": patient.uhid,
        "facility_id": facility_id,
        "typ": "portal",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=8)).timestamp()),
    }
    return jwt.encode(payload, _secret(), algorithm="HS256")


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired portal token.", code="portal_unauthorized") from exc
    if payload.get("typ") != "portal":
        raise UnauthorizedError("Invalid portal token type.", code="portal_unauthorized")
    return payload


def login(*, facility, uhid: str, mobile: str) -> dict:
    uhid = (uhid or "").strip()
    mobile = (mobile or "").strip()
    if not uhid or not mobile:
        raise AppError("UHID and mobile are required.", code="validation")
    try:
        patient = Patient.objects.get(organization=facility.organization, uhid=uhid)
    except Patient.DoesNotExist as exc:
        raise UnauthorizedError("Patient not found.", code="portal_unauthorized") from exc
    if (patient.mobile or "").strip()[-10:] != mobile[-10:]:
        raise UnauthorizedError("Mobile does not match.", code="portal_unauthorized")
    token = issue_token(patient, facility_id=str(facility.id))
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": 8 * 3600,
        "patient": {
            "id": str(patient.id),
            "uhid": patient.uhid,
            "full_name": patient.full_name,
            "mobile": patient.mobile,
        },
    }


def patient_from_request(request, facility) -> Patient:
    header = request.META.get("HTTP_AUTHORIZATION") or ""
    if not header.lower().startswith("bearer "):
        raise UnauthorizedError("Bearer token required.", code="portal_unauthorized")
    payload = decode_token(header.split(" ", 1)[1].strip())
    if payload.get("facility_id") != str(facility.id):
        raise UnauthorizedError("Token facility mismatch.", code="portal_unauthorized")
    try:
        return Patient.objects.get(id=payload["sub"], organization=facility.organization)
    except Patient.DoesNotExist as exc:
        raise UnauthorizedError("Patient not found.", code="portal_unauthorized") from exc


def snapshot(facility, patient: Patient) -> dict:
    appointments = [
        {
            "id": str(a.id),
            "service_date": a.service_date.isoformat(),
            "token": a.token,
            "doctor": a.doctor.name,
            "status": a.status,
        }
        for a in Appointment.objects.filter(facility=facility, patient=patient)
        .select_related("doctor")
        .order_by("-service_date")[:20]
    ]
    visits = [
        {
            "id": str(v.id),
            "visit_no": v.visit_no,
            "doctor": v.doctor.name,
            "created_at": v.created_at.isoformat(),
        }
        for v in Visit.objects.filter(facility=facility, patient=patient)
        .select_related("doctor")
        .order_by("-created_at")[:20]
    ]
    bills = [
        {
            "id": str(b.id),
            "bill_no": b.bill_no,
            "net_amount": str(b.net_amount),
            "due_amount": str(b.due_amount),
            "status": b.status,
            "created_at": b.created_at.isoformat(),
        }
        for b in Bill.objects.filter(facility=facility, patient=patient).order_by("-created_at")[:20]
    ]
    labs = [
        {
            "id": str(o.id),
            "lab_no": o.lab_no,
            "created_at": o.created_at.isoformat(),
        }
        for o in LabOrder.objects.filter(facility=facility, patient=patient).order_by("-created_at")[:20]
    ]
    rads = [
        {
            "id": str(o.id),
            "rad_no": o.rad_no,
            "created_at": o.created_at.isoformat(),
        }
        for o in RadiologyOrder.objects.filter(facility=facility, patient=patient).order_by(
            "-created_at"
        )[:20]
    ]
    return {
        "patient": {
            "id": str(patient.id),
            "uhid": patient.uhid,
            "full_name": patient.full_name,
            "mobile": patient.mobile,
        },
        "appointments": appointments,
        "visits": visits,
        "bills": bills,
        "lab_orders": labs,
        "radiology_orders": rads,
    }
