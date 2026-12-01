"""Report catalog, execution, and dashboard."""

from __future__ import annotations

from apps.accounts.permissions import require_permission
from apps.audit.services import record_audit
from apps.reports.engine import CATALOG, dashboard_snapshot, run_report
from apps.reports.models import ReportDefinition


def sync_report_catalog() -> None:
    for item in CATALOG:
        ReportDefinition.objects.update_or_create(
            code=item["code"],
            defaults={
                "name": item["name"],
                "category": item["category"],
                "description": item.get("description") or "",
                "parameters_schema": item.get("parameters_schema") or [],
                "is_active": True,
            },
        )


def list_catalog(facility, actor) -> list[dict]:
    require_permission(actor, facility, "reports.read")
    sync_report_catalog()
    return [
        {
            "id": str(row.id),
            "code": row.code,
            "name": row.name,
            "category": row.category,
            "description": row.description,
            "parameters_schema": row.parameters_schema,
        }
        for row in ReportDefinition.objects.filter(is_active=True)
    ]


def execute_report(*, actor, facility, code: str, params: dict, request=None) -> dict:
    require_permission(actor, facility, "reports.read")
    result = run_report(code, facility, params or {}, actor=actor)
    record_audit(
        actor=actor,
        facility=facility,
        action="reports.run",
        entity_type="ReportDefinition",
        entity_id=code,
        after={"row_count": result.get("row_count"), "params": params or {}},
        request=request,
    )
    return result


def get_dashboard(*, actor, facility) -> dict:
    require_permission(actor, facility, "dashboard.view")
    return dashboard_snapshot(facility)
