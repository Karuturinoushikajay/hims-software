"""TPA/insurance pre-authorization and claims."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.accounts.permissions import require_permission
from apps.audit.services import record_audit
from apps.billing.models import Bill
from apps.billing.services import facility_today
from apps.common.exceptions import AppError
from apps.common.money import money as as_money
from apps.insurance.models import ClaimStatus, InsuranceClaim, InsurancePreAuth, PreAuthStatus
from apps.ipd.models import IpAdmission
from apps.masters.models import OrganizationParty
from apps.numbering.models import DocumentType
from apps.numbering.services import allocate
from apps.opd.models import Visit
from apps.patients.models import Patient


def _dec(value) -> Decimal:
    try:
        return as_money(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise AppError("Invalid amount.", code="bad_amount") from exc


def _party(facility, party_id) -> OrganizationParty:
    try:
        return OrganizationParty.objects.get(id=party_id, facility=facility, is_active=True)
    except OrganizationParty.DoesNotExist as exc:
        raise AppError("TPA/party not found.", code="not_found") from exc


def _patient(facility, patient_id) -> Patient:
    try:
        return Patient.objects.get(id=patient_id, organization=facility.organization)
    except (Patient.DoesNotExist, ValueError) as exc:
        raise AppError("Patient not found.", code="not_found") from exc


def preauth_payload(row: InsurancePreAuth) -> dict:
    return {
        "id": str(row.id),
        "preauth_no": row.preauth_no,
        "patient_id": str(row.patient_id),
        "patient_name": row.patient.full_name,
        "uhid": row.patient.uhid,
        "party_id": str(row.party_id),
        "party_name": row.party.name,
        "visit_id": str(row.visit_id) if row.visit_id else None,
        "admission_id": str(row.admission_id) if row.admission_id else None,
        "policy_number": row.policy_number,
        "member_id": row.member_id,
        "requested_amount": str(row.requested_amount),
        "approved_amount": str(row.approved_amount),
        "status": row.status,
        "diagnosis": row.diagnosis,
        "remarks": row.remarks,
    }


def claim_payload(row: InsuranceClaim) -> dict:
    return {
        "id": str(row.id),
        "claim_no": row.claim_no,
        "patient_id": str(row.patient_id),
        "patient_name": row.patient.full_name,
        "uhid": row.patient.uhid,
        "party_id": str(row.party_id),
        "party_name": row.party.name,
        "preauth_id": str(row.preauth_id) if row.preauth_id else None,
        "bill_id": str(row.bill_id) if row.bill_id else None,
        "claimed_amount": str(row.claimed_amount),
        "approved_amount": str(row.approved_amount),
        "settled_amount": str(row.settled_amount),
        "status": row.status,
        "remarks": row.remarks,
    }


def list_preauths(facility, *, status: str = "") -> list[dict]:
    qs = InsurancePreAuth.objects.filter(facility=facility).select_related("patient", "party")
    if status:
        qs = qs.filter(status=status)
    return [preauth_payload(r) for r in qs[:200]]


def list_claims(facility, *, status: str = "") -> list[dict]:
    qs = InsuranceClaim.objects.filter(facility=facility).select_related("patient", "party")
    if status:
        qs = qs.filter(status=status)
    return [claim_payload(r) for r in qs[:200]]


@transaction.atomic
def create_preauth(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "insurance.write")
    key = str(data.get("idempotency_key") or "").strip()
    if key:
        existing = InsurancePreAuth.objects.filter(facility=facility, idempotency_key=key).first()
        if existing:
            return preauth_payload(existing)
    patient = _patient(facility, data.get("patient_id"))
    party = _party(facility, data.get("party_id"))
    visit = None
    admission = None
    if data.get("visit_id"):
        try:
            visit = Visit.objects.get(id=data["visit_id"], facility=facility, patient=patient)
        except Visit.DoesNotExist as exc:
            raise AppError("Visit not found.", code="not_found") from exc
    if data.get("admission_id"):
        try:
            admission = IpAdmission.objects.get(
                id=data["admission_id"], facility=facility, patient=patient
            )
        except IpAdmission.DoesNotExist as exc:
            raise AppError("Admission not found.", code="not_found") from exc
    preauth_no = allocate(
        document_type=DocumentType.PREAUTH, facility=facility, on_date=facility_today(facility)
    )
    row = InsurancePreAuth.objects.create(
        facility=facility,
        preauth_no=preauth_no,
        patient=patient,
        party=party,
        visit=visit,
        admission=admission,
        policy_number=str(data.get("policy_number") or "").strip(),
        member_id=str(data.get("member_id") or "").strip(),
        requested_amount=_dec(data.get("requested_amount") or 0),
        diagnosis=str(data.get("diagnosis") or "").strip(),
        remarks=str(data.get("remarks") or "").strip(),
        status=PreAuthStatus.DRAFT,
        created_by=actor,
        idempotency_key=key,
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="insurance.preauth.create",
        entity_type="InsurancePreAuth",
        entity_id=str(row.id),
        after=preauth_payload(row),
        request=request,
    )
    return preauth_payload(row)


@transaction.atomic
def submit_preauth(*, actor, facility, preauth_id, request=None) -> dict:
    require_permission(actor, facility, "insurance.write")
    row = _get_preauth(facility, preauth_id)
    if row.status != PreAuthStatus.DRAFT:
        raise AppError("Only draft pre-auths can be submitted.", code="bad_status")
    row.status = PreAuthStatus.SUBMITTED
    row.save(update_fields=["status", "updated_at"])
    record_audit(
        actor=actor,
        facility=facility,
        action="insurance.preauth.submit",
        entity_type="InsurancePreAuth",
        entity_id=str(row.id),
        request=request,
    )
    return preauth_payload(row)


@transaction.atomic
def decide_preauth(*, actor, facility, preauth_id, data, request=None) -> dict:
    require_permission(actor, facility, "insurance.decide")
    row = _get_preauth(facility, preauth_id)
    if row.status != PreAuthStatus.SUBMITTED:
        raise AppError("Only submitted pre-auths can be decided.", code="bad_status")
    decision = str(data.get("decision") or "").upper()
    if decision not in (PreAuthStatus.APPROVED, PreAuthStatus.REJECTED):
        raise AppError("decision must be APPROVED or REJECTED.", code="validation")
    row.status = decision
    if decision == PreAuthStatus.APPROVED:
        row.approved_amount = _dec(data.get("approved_amount") or row.requested_amount)
    row.remarks = str(data.get("remarks") or row.remarks).strip()
    row.decided_by = actor
    row.decided_at = timezone.now()
    row.save(
        update_fields=[
            "status",
            "approved_amount",
            "remarks",
            "decided_by",
            "decided_at",
            "updated_at",
        ]
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="insurance.preauth.decide",
        entity_type="InsurancePreAuth",
        entity_id=str(row.id),
        after=preauth_payload(row),
        request=request,
    )
    return preauth_payload(row)


def _get_preauth(facility, preauth_id) -> InsurancePreAuth:
    try:
        return InsurancePreAuth.objects.select_related("patient", "party").get(
            id=preauth_id, facility=facility
        )
    except InsurancePreAuth.DoesNotExist as exc:
        raise AppError("Pre-auth not found.", code="not_found") from exc


@transaction.atomic
def create_claim(*, actor, facility, data, request=None) -> dict:
    require_permission(actor, facility, "insurance.write")
    key = str(data.get("idempotency_key") or "").strip()
    if key:
        existing = InsuranceClaim.objects.filter(facility=facility, idempotency_key=key).first()
        if existing:
            return claim_payload(existing)
    patient = _patient(facility, data.get("patient_id"))
    party = _party(facility, data.get("party_id"))
    preauth = None
    if data.get("preauth_id"):
        preauth = _get_preauth(facility, data["preauth_id"])
        if preauth.patient_id != patient.id:
            raise AppError("Pre-auth patient mismatch.", code="validation")
    bill = None
    claimed = _dec(data.get("claimed_amount") or 0)
    if data.get("bill_id"):
        try:
            bill = Bill.objects.get(id=data["bill_id"], facility=facility, patient=patient)
        except Bill.DoesNotExist as exc:
            raise AppError("Bill not found.", code="not_found") from exc
        if claimed <= 0:
            claimed = bill.net_amount
    claim_no = allocate(
        document_type=DocumentType.CLAIM, facility=facility, on_date=facility_today(facility)
    )
    row = InsuranceClaim.objects.create(
        facility=facility,
        claim_no=claim_no,
        patient=patient,
        party=party,
        preauth=preauth,
        bill=bill,
        claimed_amount=claimed,
        remarks=str(data.get("remarks") or "").strip(),
        status=ClaimStatus.DRAFT,
        created_by=actor,
        idempotency_key=key,
    )
    record_audit(
        actor=actor,
        facility=facility,
        action="insurance.claim.create",
        entity_type="InsuranceClaim",
        entity_id=str(row.id),
        after=claim_payload(row),
        request=request,
    )
    return claim_payload(row)


@transaction.atomic
def submit_claim(*, actor, facility, claim_id, request=None) -> dict:
    require_permission(actor, facility, "insurance.write")
    row = _get_claim(facility, claim_id)
    if row.status != ClaimStatus.DRAFT:
        raise AppError("Only draft claims can be submitted.", code="bad_status")
    row.status = ClaimStatus.SUBMITTED
    row.save(update_fields=["status", "updated_at"])
    return claim_payload(row)


@transaction.atomic
def decide_claim(*, actor, facility, claim_id, data, request=None) -> dict:
    require_permission(actor, facility, "insurance.decide")
    row = _get_claim(facility, claim_id)
    if row.status not in (ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW):
        raise AppError("Claim cannot be decided in its current status.", code="bad_status")
    decision = str(data.get("decision") or "").upper()
    if decision not in (ClaimStatus.APPROVED, ClaimStatus.REJECTED):
        raise AppError("decision must be APPROVED or REJECTED.", code="validation")
    row.status = decision
    if decision == ClaimStatus.APPROVED:
        row.approved_amount = _dec(data.get("approved_amount") or row.claimed_amount)
    row.remarks = str(data.get("remarks") or row.remarks).strip()
    row.decided_by = actor
    row.decided_at = timezone.now()
    row.save(
        update_fields=[
            "status",
            "approved_amount",
            "remarks",
            "decided_by",
            "decided_at",
            "updated_at",
        ]
    )
    return claim_payload(row)


@transaction.atomic
def settle_claim(*, actor, facility, claim_id, data, request=None) -> dict:
    require_permission(actor, facility, "insurance.settle")
    row = _get_claim(facility, claim_id)
    if row.status != ClaimStatus.APPROVED:
        raise AppError("Only approved claims can be settled.", code="bad_status")
    row.settled_amount = _dec(data.get("settled_amount") or row.approved_amount)
    row.status = ClaimStatus.SETTLED
    row.settled_at = timezone.now()
    row.save(update_fields=["settled_amount", "status", "settled_at", "updated_at"])
    record_audit(
        actor=actor,
        facility=facility,
        action="insurance.claim.settle",
        entity_type="InsuranceClaim",
        entity_id=str(row.id),
        after=claim_payload(row),
        request=request,
    )
    return claim_payload(row)


def _get_claim(facility, claim_id) -> InsuranceClaim:
    try:
        return InsuranceClaim.objects.select_related("patient", "party").get(
            id=claim_id, facility=facility
        )
    except InsuranceClaim.DoesNotExist as exc:
        raise AppError("Claim not found.", code="not_found") from exc
