import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, client_ip, get_tenant_db
from app.core.storage import private_storage
from app.models.entities import Organization, Report
from app.schemas.dto import ReportCreateRequest, ReportResponse
from app.services import portal_store
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("", response_model=list[ReportResponse])
async def list_reports(
    principal: AuthPrincipal = Depends(authorize("export")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(100, ge=1, le=100),
) -> list[ReportResponse]:
    rows = (
        (
            await db.execute(
                select(Report)
                .where(Report.org_id == principal.org_id)
                .offset(offset)
                .limit(limit)
                .order_by(Report.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [ReportResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post("", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def create_report(
    payload: ReportCreateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("export")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> ReportResponse:
    content = json.dumps(
        {
            "title": payload.title,
            "data_source": payload.data_source,
            "payload": payload.payload,
        },
        indent=2,
    ).encode("utf-8")
    storage_key = private_storage.save_bytes(
        principal.org_id, content, extension=".json"
    )
    report = Report(
        org_id=principal.org_id,
        created_by_user_id=principal.user_id,
        title=payload.title,
        storage_key=storage_key,
        data_source=payload.data_source,
    )
    db.add(report)
    await db.flush()
    org = await db.scalar(
        select(Organization).where(Organization.id == principal.org_id)
    )
    portal_store.record_report_metadata(
        report_id=str(report.id),
        org_id=str(principal.org_id),
        org_name=org.name if org else "",
        org_slug=org.slug if org else "",
        created_by_email=principal.email,
        created_by_name=principal.full_name,
        title=report.title,
        data_source=report.data_source,
        created_at=report.created_at.isoformat(),
    )
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="report.created",
        entity_type="report",
        entity_id=report.id,
        ip_address=client_ip(request),
        metadata={"title": report.title, "data_source": report.data_source},
    )
    return ReportResponse.model_validate(report, from_attributes=True)


@router.get("/{report_id}/download")
async def download_report(
    report_id: UUID,
    principal: AuthPrincipal = Depends(authorize("export")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> Response:
    report = (
        await db.execute(
            select(Report)
            .where(Report.org_id == principal.org_id)
            .where(Report.id == report_id)
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found"
        )
    data = private_storage.read_bytes(principal.org_id, report.storage_key)
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="report.downloaded",
        entity_type="report",
        entity_id=report.id,
    )
    return Response(
        content=data,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="nimbusiq-report-{report.id}.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(
    report_id: UUID,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("settings")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> None:
    report = (
        await db.execute(
            select(Report)
            .where(Report.org_id == principal.org_id)
            .where(Report.id == report_id)
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found"
        )
    storage_key = report.storage_key
    await db.delete(report)
    private_storage.delete(principal.org_id, storage_key)
    portal_store.remove_report_metadata(str(report_id))
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="report.deleted",
        entity_type="report",
        entity_id=report_id,
        ip_address=client_ip(request),
    )
