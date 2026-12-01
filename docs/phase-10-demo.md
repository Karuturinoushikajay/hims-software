# Phase 10 demo — Insurance, OT, portal, ABDM, AI

## Insurance

Sign in as `accountant`. Open **Insurance**. Search a patient, pick **Demo TPA**, create a pre-auth, **Submit**, then **Approve**. Create a claim from API or later UI work, then settle.

## OT / ICU

Sign in as `doctor`. Open **OT / ICU**. Schedule a case on OT-1 with start/end times. Overlapping bookings are blocked. Admit the patient (receptionist), then as `nurse` post an ICU chart entry via `POST /api/v1/ot/icu-chart`.

## Patient portal (JWT)

No staff session required. Call:

`POST /api/v1/portal/login` with `{ "uhid", "mobile", "facility_code": "DMSH" }`

then `GET /api/v1/portal/me` with `Authorization: Bearer <token>`.

## ABDM

As `receptionist`, open **ABDM**, link an ABHA number (local stub verification), request and grant consent.

## AI assist

As `doctor`, open **AI assist**, paste a visit id, request ICD coding or note summary, then **Accept & apply** or **Reject**. Suggestions never write clinical data without review.

## Out of scope for this phase

Native mobile app UI, live NHA ABDM gateway calls, HR/payroll, and cloud/Nginx/TLS remain deferred.
