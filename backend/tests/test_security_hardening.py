import pytest
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.config import resolve_secret_key
from apps.patients.models import Patient
from apps.portal.otp import MemoryOtpSender
from apps.portal.services import OTP_INVALID_MESSAGE, OTP_SENT_MESSAGE


def test_secret_key_required_when_debug_is_off():
    with pytest.raises(ImproperlyConfigured):
        resolve_secret_key(debug=False, env_value=None)
    with pytest.raises(ImproperlyConfigured):
        resolve_secret_key(debug=False, env_value="   ")
    assert resolve_secret_key(debug=True, env_value=None) == "insecure-dev-key"
    assert resolve_secret_key(debug=False, env_value="prod-secret") == "prod-secret"


@pytest.mark.django_db
def test_login_enforces_csrf_for_anonymous_session_auth(seeded_db, settings):
    client = APIClient(enforce_csrf_checks=True)
    blocked = client.post(
        "/api/v1/auth/login",
        {"username": "facadmin", "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert blocked.status_code == 403

    csrf = client.get("/api/v1/auth/csrf")
    assert csrf.status_code == 200
    token = csrf.data["csrfToken"]
    allowed = client.post(
        "/api/v1/auth/login",
        {"username": "facadmin", "password": settings.DEMO_SEED_PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert allowed.status_code == 200, allowed.data
    assert allowed.data["username"] == "facadmin"


@pytest.mark.django_db
def test_api_docs_are_public_only_in_debug(api_client, seeded_db, settings):
    settings.DEBUG = True
    assert api_client.get("/api/schema/").status_code == 200
    assert api_client.get("/api/docs/").status_code == 200

    settings.DEBUG = False
    hidden = api_client.get("/api/schema/")
    assert hidden.status_code == 403
    assert len(hidden.content) < 2000
    docs = api_client.get("/api/docs/")
    assert docs.status_code == 403
    assert b"swagger-ui" not in docs.content.lower()

    login = api_client.post(
        "/api/v1/auth/login",
        {"username": "facadmin", "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert login.status_code == 200, login.data
    assert User.objects.get(username="facadmin").is_staff is False
    assert api_client.get("/api/schema/").status_code == 200
    assert api_client.get("/api/docs/").status_code == 200

    outsider = User.objects.create_user(username="outsider", password="Outsider!2026")
    bare = APIClient()
    signed = bare.post(
        "/api/v1/auth/login",
        {"username": "outsider", "password": "Outsider!2026"},
        format="json",
    )
    assert signed.status_code == 200, signed.data
    denied = bare.get("/api/schema/")
    assert denied.status_code == 403
    assert outsider.is_staff is False


@pytest.mark.django_db
def test_portal_otp_hides_existence_and_rate_limits(seeded_db, settings):
    settings.PORTAL_OTP_SENDER = "apps.portal.otp.MemoryOtpSender"
    settings.PORTAL_OTP_LIMIT = 3
    cache.clear()
    MemoryOtpSender.messages.clear()
    desk = APIClient()
    created = desk.post(
        "/api/v1/auth/login",
        {"username": "receptionist", "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert created.status_code == 200, created.data
    registered = desk.post(
        "/api/v1/patients/register",
        {"first_name": "Portal", "gender": "F", "mobile": "9811188001", "age_years": 28},
        format="json",
    )
    assert registered.status_code == 201, registered.data
    patient = Patient.objects.get(id=registered.data["id"])
    client = APIClient()
    ip = {"HTTP_X_FORWARDED_FOR": "203.0.113.44"}

    real = client.post(
        "/api/v1/portal/login",
        {"uhid": patient.uhid, "mobile": patient.mobile, "facility_code": "DMSH"},
        format="json",
        **ip,
    )
    missing = client.post(
        "/api/v1/portal/login",
        {"uhid": "NO-SUCH-PATIENT", "mobile": "9999999999", "facility_code": "DMSH"},
        format="json",
        **ip,
    )
    wrong_mobile = client.post(
        "/api/v1/portal/login",
        {"uhid": patient.uhid, "mobile": "1111111111", "facility_code": "DMSH"},
        format="json",
        **ip,
    )
    assert real.status_code == missing.status_code == wrong_mobile.status_code == 200
    assert real.data == missing.data == wrong_mobile.data
    assert real.data["message"] == OTP_SENT_MESSAGE
    assert real.data["otp_required"] is True
    assert "access_token" not in real.data
    assert "patient" not in real.data
    assert len(MemoryOtpSender.messages) == 1

    bad_code = client.post(
        "/api/v1/portal/verify",
        {
            "uhid": patient.uhid,
            "mobile": patient.mobile,
            "facility_code": "DMSH",
            "otp": "000000",
        },
        format="json",
        **ip,
    )
    unknown = client.post(
        "/api/v1/portal/verify",
        {
            "uhid": "NO-SUCH-PATIENT",
            "mobile": "9999999999",
            "facility_code": "DMSH",
            "otp": "000000",
        },
        format="json",
        **ip,
    )
    assert bad_code.status_code == unknown.status_code == 401
    assert bad_code.data["message"] == unknown.data["message"] == OTP_INVALID_MESSAGE

    code = MemoryOtpSender.messages[0]["code"]
    verified = client.post(
        "/api/v1/portal/verify",
        {
            "uhid": patient.uhid,
            "mobile": patient.mobile,
            "facility_code": "DMSH",
            "otp": code,
        },
        format="json",
        **ip,
    )
    assert verified.status_code == 200, verified.data
    assert verified.data["access_token"]
    assert verified.data["patient"]["uhid"] == patient.uhid

    limited = APIClient()
    limit_ip = {"HTTP_X_FORWARDED_FOR": "203.0.113.55"}
    for _ in range(3):
        ok = limited.post(
            "/api/v1/portal/login",
            {"uhid": "RATE-LIMIT", "mobile": "8888888888", "facility_code": "DMSH"},
            format="json",
            **limit_ip,
        )
        assert ok.status_code == 200
    blocked = limited.post(
        "/api/v1/portal/login",
        {"uhid": "RATE-LIMIT", "mobile": "8888888888", "facility_code": "DMSH"},
        format="json",
        **limit_ip,
    )
    assert blocked.status_code == 429
    assert blocked.data["code"] == "portal_throttled"
