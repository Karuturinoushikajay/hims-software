from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.clinical.models import ClinicalNote, Diagnosis
from apps.insurance.models import ClaimStatus, PreAuthStatus
from apps.masters.models import Doctor, OrganizationParty, Procedure
from apps.ot.models import OtTheatre
from apps.patients.models import PatientIdentifier


def _login(username="facadmin"):
    client = APIClient()
    res = client.post(
        "/api/v1/auth/login",
        {"username": username, "password": settings.DEMO_SEED_PASSWORD},
        format="json",
    )
    assert res.status_code == 200, res.data
    return client


def _patient(client, mobile="9811100010"):
    res = client.post(
        "/api/v1/patients/register",
        {"first_name": "PhaseTen", "gender": "F", "mobile": mobile, "age_years": 40},
        format="json",
    )
    assert res.status_code == 201, res.data
    return res.data


@pytest.mark.django_db
def test_insurance_preauth_claim_settle(seeded_db):
    reception = _login("receptionist")
    patient = _patient(reception, "9811100011")
    client = _login("accountant")
    party = OrganizationParty.objects.filter(kind="TPA").first()
    assert party

    pre = client.post(
        "/api/v1/insurance/preauths",
        {
            "patient_id": patient["id"],
            "party_id": str(party.id),
            "policy_number": "POL-100",
            "requested_amount": "15000.00",
            "diagnosis": "URI",
            "idempotency_key": "p10-pre-1",
        },
        format="json",
    )
    assert pre.status_code == 201, pre.data
    submit = client.post(f"/api/v1/insurance/preauths/{pre.data['id']}/submit", {}, format="json")
    assert submit.status_code == 200
    decide = client.post(
        f"/api/v1/insurance/preauths/{pre.data['id']}/decide",
        {"decision": "APPROVED", "approved_amount": "12000.00"},
        format="json",
    )
    assert decide.status_code == 200
    assert decide.data["status"] == PreAuthStatus.APPROVED

    claim = client.post(
        "/api/v1/insurance/claims",
        {
            "patient_id": patient["id"],
            "party_id": str(party.id),
            "preauth_id": pre.data["id"],
            "claimed_amount": "12000.00",
            "idempotency_key": "p10-claim-1",
        },
        format="json",
    )
    assert claim.status_code == 201, claim.data
    assert client.post(f"/api/v1/insurance/claims/{claim.data['id']}/submit", {}, format="json").status_code == 200
    assert (
        client.post(
            f"/api/v1/insurance/claims/{claim.data['id']}/decide",
            {"decision": "APPROVED", "approved_amount": "11000.00"},
            format="json",
        ).status_code
        == 200
    )
    settled = client.post(
        f"/api/v1/insurance/claims/{claim.data['id']}/settle",
        {"settled_amount": "11000.00"},
        format="json",
    )
    assert settled.status_code == 200
    assert settled.data["status"] == ClaimStatus.SETTLED


@pytest.mark.django_db
def test_ot_schedule_and_icu_chart(seeded_db):
    reception = _login("receptionist")
    patient = _patient(reception, "9811100012")
    client = _login("doctor")
    theatre = OtTheatre.objects.filter(code="OT-1").first()
    doctor = Doctor.objects.filter(is_active=True).first()
    procedure = Procedure.objects.filter(is_active=True).first()
    start = timezone.now() + timedelta(hours=2)
    end = start + timedelta(hours=1)
    case = client.post(
        "/api/v1/ot/cases",
        {
            "theatre_id": str(theatre.id),
            "patient_id": patient["id"],
            "surgeon_id": str(doctor.id),
            "procedure_id": str(procedure.id) if procedure else None,
            "scheduled_start": start.isoformat(),
            "scheduled_end": end.isoformat(),
            "idempotency_key": "p10-ot-1",
        },
        format="json",
    )
    assert case.status_code == 201, case.data
    overlap = client.post(
        "/api/v1/ot/cases",
        {
            "theatre_id": str(theatre.id),
            "patient_id": patient["id"],
            "surgeon_id": str(doctor.id),
            "scheduled_start": (start + timedelta(minutes=15)).isoformat(),
            "scheduled_end": (end + timedelta(minutes=15)).isoformat(),
        },
        format="json",
    )
    assert overlap.status_code == 400

    # Admit then ICU chart as nurse
    receptionist = _login("receptionist")
    from apps.masters.models import Bed

    bed = Bed.objects.filter(status="VACANT").first()
    admit = receptionist.post(
        "/api/v1/ipd/admissions",
        {
            "patient_id": patient["id"],
            "doctor_id": str(doctor.id),
            "bed_id": str(bed.id),
            "advance_amount": "500.00",
        },
        format="json",
    )
    assert admit.status_code == 201, admit.data
    nurse = _login("nurse")
    chart = nurse.post(
        "/api/v1/ot/icu-chart",
        {
            "admission_id": admit.data["id"],
            "pulse": 88,
            "bp_systolic": 120,
            "bp_diastolic": 80,
            "spo2": 98,
            "notes": "Stable",
        },
        format="json",
    )
    assert chart.status_code == 201, chart.data


@pytest.mark.django_db
def test_portal_jwt_abdm_and_ai_review(seeded_db, settings):
    settings.PORTAL_OTP_SENDER = "apps.portal.otp.MemoryOtpSender"
    from apps.portal.otp import MemoryOtpSender

    MemoryOtpSender.messages.clear()
    staff = _login("receptionist")
    patient = _patient(staff, "9811100013")

    # Create a visit/note for AI
    doctor_user = _login("doctor")
    doctors = doctor_user.get("/api/v1/opd/lookups")
    assert doctors.status_code == 200
    # Book via consult flow: register already done; create appointment+visit through existing APIs
    from apps.accounts.models import User
    from apps.masters.models import Doctor
    from apps.opd.models import Visit
    from apps.patients.models import Patient

    doc = Doctor.objects.filter(is_active=True).first()
    p = Patient.objects.get(id=patient["id"])
    author = User.objects.get(username="doctor")
    visit = Visit.objects.create(
        facility=doc.facility,
        patient=p,
        visit_no=f"TEST/VISIT/P10-{p.uhid[-6:]}",
        doctor=doc,
    )
    ClinicalNote.objects.create(
        visit=visit,
        facility=doc.facility,
        doctor=doc,
        author=author,
        complaints="Fever and cough for 3 days",
        history="URI symptoms",
        examination="Throat congested",
        advice="Rest and fluids",
    )

    ai = doctor_user.post(
        "/api/v1/ai/suggestions",
        {"visit_id": str(visit.id), "kind": "ICD_CODING"},
        format="json",
    )
    assert ai.status_code == 201, ai.data
    assert ai.data["status"] == "PENDING_REVIEW"
    assert ai.data["requires_human_review"] is True
    review = doctor_user.post(
        f"/api/v1/ai/suggestions/{ai.data['id']}/review",
        {"decision": "ACCEPTED", "apply": True, "notes": "Looks right"},
        format="json",
    )
    assert review.status_code == 200, review.data
    assert review.data["status"] == "ACCEPTED"
    assert Diagnosis.objects.filter(visit=visit).exists()

    summary = doctor_user.post(
        "/api/v1/ai/suggestions",
        {"visit_id": str(visit.id), "kind": "NOTE_SUMMARY"},
        format="json",
    )
    assert summary.status_code == 201
    reject = doctor_user.post(
        f"/api/v1/ai/suggestions/{summary.data['id']}/review",
        {"decision": "REJECTED", "notes": "Too generic"},
        format="json",
    )
    assert reject.status_code == 200
    assert reject.data["status"] == "REJECTED"

    abha = staff.post(
        "/api/v1/abdm/abha-links",
        {"patient_id": patient["id"], "abha_number": "12-3456-7890-1234"},
        format="json",
    )
    assert abha.status_code == 201, abha.data
    assert abha.data["status"] == "VERIFIED"
    assert PatientIdentifier.objects.filter(patient_id=patient["id"], kind="ABHA").exists()
    consent = staff.post(
        "/api/v1/abdm/consents",
        {"patient_id": patient["id"], "purpose": "Care management"},
        format="json",
    )
    assert consent.status_code == 201
    granted = staff.post(
        f"/api/v1/abdm/consents/{consent.data['id']}/decide",
        {"decision": "GRANTED"},
        format="json",
    )
    assert granted.status_code == 200
    assert granted.data["status"] == "GRANTED"

    portal = APIClient()
    started = portal.post(
        "/api/v1/portal/login",
        {"uhid": patient["uhid"], "mobile": patient["mobile"], "facility_code": "DMSH"},
        format="json",
    )
    assert started.status_code == 200, started.data
    assert started.data["otp_required"] is True
    assert "access_token" not in started.data
    code = MemoryOtpSender.messages[-1]["code"]
    login = portal.post(
        "/api/v1/portal/verify",
        {
            "uhid": patient["uhid"],
            "mobile": patient["mobile"],
            "facility_code": "DMSH",
            "otp": code,
        },
        format="json",
    )
    assert login.status_code == 200, login.data
    token = login.data["access_token"]
    me = portal.get("/api/v1/portal/me?facility_code=DMSH", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert me.status_code == 200, me.data
    assert me.data["patient"]["uhid"] == patient["uhid"]
    assert "bills" in me.data
