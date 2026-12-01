"""Patient portal: OTP login and read-only clinical/billing snapshot."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from django.conf import settings
from django.core.cache import cache

from apps.billing.models import Bill
from apps.common.exceptions import AppError, ThrottledError, UnauthorizedError
from apps.laboratory.models import LabOrder
from apps.opd.models import Appointment, Visit
from apps.patients.models import Patient
from apps.portal.otp import get_sender
from apps.radiology.models import RadiologyOrder

OTP_SENT_MESSAGE = "If the details match our records, a verification code has been sent."
OTP_INVALID_MESSAGE = "Invalid or expired code."
OTP_THROTTLE_MESSAGE = "Too many attempts. Try again later."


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


def _client_ip(request) -> str:
    if request is None:
        return ""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def _digits(value: str) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


def _mobile_key(mobile: str) -> str:
    digits = _digits(mobile)
    return digits[-10:] if len(digits) >= 10 else digits


def _require_identity(uhid: str, mobile: str) -> tuple[str, str]:
    uhid = (uhid or "").strip()
    mobile = (mobile or "").strip()
    if not uhid or not mobile:
        raise AppError("UHID and mobile are required.", code="validation")
    return uhid, mobile


def _over_limit(key: str, limit: int) -> bool:
    return int(cache.get(key, 0) or 0) >= limit


def _record_attempt(key: str, window: int) -> None:
    cache.set(key, int(cache.get(key, 0) or 0) + 1, window)


def _bump(key: str, *, limit: int, window: int) -> None:
    if _over_limit(key, limit):
        raise ThrottledError(OTP_THROTTLE_MESSAGE, code="portal_throttled")
    _record_attempt(key, window)


def _otp_cache_key(facility_id: str, uhid: str, mobile: str) -> str:
    return f"portal_otp:{facility_id}:{uhid.lower()}:{_mobile_key(mobile)}"


def _hash_code(salt: str, code: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def _matching_patient(facility, uhid: str, mobile: str) -> Patient | None:
    try:
        patient = Patient.objects.get(organization=facility.organization, uhid=uhid)
    except Patient.DoesNotExist:
        return None
    if _mobile_key(patient.mobile or "") != _mobile_key(mobile):
        return None
    return patient


def _uniform_start() -> dict:
    return {"otp_required": True, "message": OTP_SENT_MESSAGE}


def start_login(*, facility, uhid: str, mobile: str, request=None) -> dict:
    """Begin portal login. The response does not reveal whether the patient exists."""
    uhid, mobile = _require_identity(uhid, mobile)
    limit = int(getattr(settings, "PORTAL_OTP_LIMIT", 5))
    window = int(getattr(settings, "PORTAL_OTP_WINDOW_SECONDS", 900))
    ip = _client_ip(request)
    _bump(f"portal_otp_req:ip:{ip}", limit=limit, window=window)
    _bump(f"portal_otp_req:id:{facility.id}:{uhid.lower()}", limit=limit, window=window)

    patient = _matching_patient(facility, uhid, mobile)
    if patient is None:
        return _uniform_start()

    code = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(16)
    ttl = int(getattr(settings, "PORTAL_OTP_TTL_SECONDS", 300))
    cache.set(
        _otp_cache_key(str(facility.id), uhid, mobile),
        {"salt": salt, "digest": _hash_code(salt, code)},
        ttl,
    )
    get_sender().send(mobile=patient.mobile or mobile, code=code, facility_code=facility.code)
    return _uniform_start()


def verify_login(*, facility, uhid: str, mobile: str, otp: str, request=None) -> dict:
    uhid, mobile = _require_identity(uhid, mobile)
    code = (otp or "").strip()
    if not code:
        raise AppError("Verification code is required.", code="validation")

    limit = int(getattr(settings, "PORTAL_OTP_LIMIT", 5))
    window = int(getattr(settings, "PORTAL_OTP_WINDOW_SECONDS", 900))
    ip = _client_ip(request)
    try_ip = f"portal_otp_try:ip:{ip}"
    try_id = f"portal_otp_try:id:{facility.id}:{uhid.lower()}:{_mobile_key(mobile)}"
    if _over_limit(try_ip, limit) or _over_limit(try_id, limit):
        raise ThrottledError(OTP_THROTTLE_MESSAGE, code="portal_throttled")

    stored = cache.get(_otp_cache_key(str(facility.id), uhid, mobile))
    presented = _hash_code(stored["salt"], code) if stored else _hash_code("missing", code)
    expected = stored["digest"] if stored else _hash_code("missing", "000000")
    if not stored or not hmac.compare_digest(presented, expected):
        _record_attempt(try_ip, window)
        _record_attempt(try_id, window)
        raise UnauthorizedError(OTP_INVALID_MESSAGE, code="portal_unauthorized")

    patient = _matching_patient(facility, uhid, mobile)
    if patient is None:
        raise UnauthorizedError(OTP_INVALID_MESSAGE, code="portal_unauthorized")

    cache.delete(_otp_cache_key(str(facility.id), uhid, mobile))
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
