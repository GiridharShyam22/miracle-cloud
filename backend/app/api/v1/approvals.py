"""Phase 6 REST endpoints for human approval and verified execution history."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, client_ip, get_tenant_db
from app.schemas.dto import StrictModel
from app.services import approval_service
from app.services.authz_service import AuthPrincipal

router = APIRouter(tags=["Approvals & Execution"])

DB = Annotated[AsyncSession, Depends(get_tenant_db, scope="function")]
Reader = Annotated[AuthPrincipal, Depends(authorize("read"))]
Approver = Annotated[AuthPrincipal, Depends(authorize("approve"))]


class DecisionRequest(StrictModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=1000)


@router.get("/approvals")
async def list_approvals(
    db: DB,
    actor: Reader,
    run_id: UUID | None = None,
    status: Literal[
        "pending_approval", "approved", "rejected", "executed", "blocked", "failed"
    ]
    | None = None,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
):
    return {
        "items": await approval_service.list_approvals(
            db, actor.org_id, status, limit, offset, run_id
        )
    }


@router.post("/approvals/{recommendation_id}/decide")
async def decide(
    recommendation_id: UUID,
    payload: DecisionRequest,
    request: Request,
    db: DB,
    actor: Approver,
):
    return await approval_service.decide_recommendation(
        db,
        actor=actor,
        recommendation_id=recommendation_id,
        decision=payload.decision,
        comment=payload.comment,
        ip_address=client_ip(request),
    )


@router.get("/executions")
async def list_executions(
    db: DB,
    actor: Reader,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
):
    return {"items": await approval_service.list_executions(db, limit, offset)}


class ExecuteRequest(StrictModel):
    decision_id: UUID
    mode: Literal["simulation"]


@router.post("/approvals/{recommendation_id}/execute")
async def execute(
    recommendation_id: UUID,
    payload: ExecuteRequest,
    request: Request,
    db: DB,
    actor: Annotated[AuthPrincipal, Depends(authorize("execute"))],
):
    return await approval_service.transition(
        db,
        actor,
        recommendation_id,
        "execute",
        approval=payload.decision_id,
        ip=client_ip(request),
    )


@router.get("/approvals/summary")
async def summary(db: DB, actor: Reader, account_id: UUID | None = None):
    return await approval_service.summary(db, actor.org_id, account_id)
