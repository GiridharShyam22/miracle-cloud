from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import StrictBool

from app.api.deps import authorize
from app.api.v1.cloud_data import DB, Reader
from app.core.config import get_settings
from app.schemas.dto import StrictModel
from app.services import analysis
from app.services.authz_service import AuthPrincipal
from app.services.groq_service import groq_service

router = APIRouter(tags=["Simulation intelligence"])


class StartRun(StrictModel):
    account_id: UUID
    use_groq: StrictBool = False


@router.post("/agents/runs", status_code=201)
async def start(
    body: StartRun, actor: Annotated[AuthPrincipal, Depends(authorize("analyze"))]
):
    key = await analysis.run(actor, body.account_id, body.use_groq)
    return {"id": key, "status": "completed", "data_source": "simulated"}


@router.get("/agents/runs")
async def history(
    db: DB,
    actor: Reader,
    account_id: UUID | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    stmt = analysis.history_query(actor.org_id)
    if account_id is not None:
        await analysis.cloud_data.account(db, actor.org_id, account_id)
        stmt = stmt.where(analysis.AnalysisRun.cloud_account_id == account_id)
    rows = await db.scalars(
        stmt.order_by(analysis.AnalysisRun.started_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return {
        "items": [analysis.header(row) for row in rows],
        "groq_enabled": get_settings().groq_enable_agents
        and groq_service.is_configured,
    }


@router.get("/agents/runs/{key}")
async def result(key: UUID, db: DB, actor: Reader):
    row = await analysis.get_run(db, actor.org_id, key)
    return {**analysis.header(row), **row.unified_summary}


@router.get("/agents/runs/{key}/tasks")
async def tasks(key: UUID, db: DB, actor: Reader):
    return await analysis.steps(db, actor.org_id, key)


@router.get("/recommendations")
async def recommendations(
    run_id: UUID,
    db: DB,
    actor: Reader,
    limit: int = Query(100, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100000),
):
    return await analysis.recommendations(db, actor.org_id, run_id, limit, offset)


@router.get("/forecasts")
async def forecasts(run_id: UUID, db: DB, actor: Reader):
    row = await analysis.get_run(db, actor.org_id, run_id)
    return {
        "data_source": "simulated",
        "run_id": row.id,
        **row.unified_summary["forecast"],
    }
