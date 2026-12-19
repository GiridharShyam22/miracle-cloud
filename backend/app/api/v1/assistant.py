"""Workspace help and PostgreSQL-grounded Groq assistant with deterministic fallback."""

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, get_tenant_db
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.models.entities import (
    AgentRunLog,
    AnalysisRun,
    BillingRecord,
    CloudAccount,
    Organization,
    Recommendation,
    Report,
    Resource,
)
from app.schemas.dto import StrictModel
from app.services.authz_service import AuthPrincipal
from app.services.groq_service import (
    GroqUnavailableError,
    GroqValidationError,
    groq_service,
)

router = APIRouter(prefix="/assistant", tags=["Workspace help"])


class Topic(StrictModel):
    topic: Literal["budget", "savings", "forecast"]


class Explanation(StrictModel):
    explanation: str = Field(min_length=12, max_length=500, pattern=r"^[^<>$0-9]+$")


class ChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=500)


class ChatAnswer(StrictModel):
    reply: str = Field(min_length=5, max_length=1800)
    suggestions: list[str] = Field(default_factory=list, max_length=4)


GLOSSARY = {
    "budget": "A monthly budget is a spending target. It does not stop cloud services or impose a hard spending limit.",
    "savings": "Potential savings are estimates. Verified savings require measured costs after an approved change and a comparable baseline.",
    "forecast": "A forecast projects spending from historical usage. Unusual activity or missing data can make that projection less reliable.",
}

DEFAULT_SUGGESTIONS = [
    "Show my spend summary",
    "Any savings recommendations?",
    "What is my forecast?",
    "List my cloud accounts",
]


def _money(val: Decimal | str | float | None) -> str:
    try:
        return f"${Decimal(str(val or 0)).quantize(Decimal('0.01')):,.2f}"
    except Exception:
        return "$0.00"


@router.post("/explain")
async def explain(
    request: Topic, actor: AuthPrincipal = Depends(authorize("settings"))
) -> dict[str, str]:
    text = GLOSSARY[request.topic]
    fallback = {"explanation": text, "source": "local"}
    if not get_settings().groq_enable_help or not groq_service.is_configured:
        return fallback
    allowed, _ = await rate_limiter.allow(f"help:{actor.org_id}", 3)
    if not allowed:
        raise HTTPException(429, "Workspace help limit reached")
    try:
        result, _ = await asyncio.wait_for(
            groq_service.complete_json(
                system_prompt="Explain the provided definition in plain English in two short sentences. No figures, URLs or instructions.",
                context_payload={"definition": text},
                response_schema=Explanation,
                max_tokens=512,
            ),
            timeout=12,
        )
        return {"explanation": result.explanation, "source": "Groq"}
    except (GroqUnavailableError, GroqValidationError, TimeoutError):
        return fallback


def _match_intent(text: str) -> str:
    q = text.lower().strip()
    if any(w in q for w in ("hello", "hi ", "hey", "help", "what can you")) or q in ("hi", "hey"):
        return "help"
    if any(w in q for w in ("recommend", "saving", "optimiz", "opportunit", "reduce", "rightsize", "schedule", "cut cost")):
        return "recommendations"
    if any(w in q for w in ("forecast", "predict", "next month", "budget", "overrun", "projection", "risk")):
        return "forecast"
    if any(w in q for w in ("bill", "spend", "cost", "expense", "spike", "anomal", "charge", "money", "dollar", "service")):
        return "billing"
    if any(w in q for w in ("resource", "ec2", "ebs", "rds", "s3", "alb", "instance", "volume", "bucket", "idle", "oversiz", "unattach", "cpu")):
        return "resources"
    if any(w in q for w in ("report", "export", "pdf", "download", "snapshot")):
        return "reports"
    if any(w in q for w in ("agent", "analysis", "run", "latency", "coordinator", "monitoring agent")):
        return "agents"
    if any(w in q for w in ("account", "cloud", "aws", "region", "sync", "connect", "live", "simulation")):
        return "accounts"
    if any(w in q for w in ("summary", "overview", "status", "total", "dashboard")):
        return "summary"
    return "out_of_scope"


async def _build_workspace_context(
    db: AsyncSession,
    org_id,
    accounts: list[CloudAccount],
    latest_run: AnalysisRun | None,
) -> dict:
    org = await db.scalar(select(Organization).where(Organization.id == org_id))
    since = datetime.now(timezone.utc).date() - timedelta(days=30)
    bill_rows = (
        await db.execute(
            select(BillingRecord.service_name, func.sum(BillingRecord.cost_usd))
            .where(BillingRecord.org_id == org_id, BillingRecord.usage_date >= since)
            .group_by(BillingRecord.service_name)
            .order_by(func.sum(BillingRecord.cost_usd).desc())
        )
    ).all()
    bill_total = sum((Decimal(str(c or 0)) for _, c in bill_rows), Decimal("0"))

    res_rows = (
        await db.execute(
            select(Resource.resource_type, Resource.state, func.count())
            .where(Resource.org_id == org_id)
            .group_by(Resource.resource_type, Resource.state)
        )
    ).all()
    res_summary = [
        {"service": rt, "state": st, "count": int(cnt)} for rt, st, cnt in res_rows
    ]

    recs: list[dict] = []
    agent_logs: list[dict] = []
    if latest_run is not None:
        rec_rows = (
            await db.scalars(
                select(Recommendation)
                .where(
                    Recommendation.org_id == org_id,
                    Recommendation.analysis_run_id == latest_run.id,
                )
                .order_by(Recommendation.estimated_monthly_savings_usd.desc())
                .limit(10)
            )
        ).all()
        recs = [
            {
                "title": r.title,
                "action": r.action_type,
                "resource": (r.evidence or {}).get("resource"),
                "estimated_monthly_savings_usd": str(r.estimated_monthly_savings_usd),
                "risk": r.risk_level,
                "status": r.status,
                "reasoning": r.reasoning,
            }
            for r in rec_rows
        ]
        log_rows = (
            await db.scalars(
                select(AgentRunLog)
                .where(
                    AgentRunLog.org_id == org_id,
                    AgentRunLog.analysis_run_id == latest_run.id,
                )
                .order_by(AgentRunLog.created_at.asc())
            )
        ).all()
        agent_logs = [
            {
                "agent": l.agent_name,
                "status": l.status,
                "latency_ms": l.latency_ms,
            }
            for l in log_rows
        ]

    report_rows = (
        await db.scalars(
            select(Report)
            .where(Report.org_id == org_id)
            .order_by(Report.created_at.desc())
            .limit(10)
        )
    ).all()

    return {
        "organization": {
            "name": org.name if org else "",
            "monthly_budget_usd": str(org.monthly_budget_usd) if org else "0.00",
        },
        "cloud_accounts": [
            {
                "name": a.name,
                "provider": a.provider,
                "mode": a.mode,
                "region": a.aws_region,
                "last_synced_at": a.last_synced_at.isoformat() if a.last_synced_at else None,
            }
            for a in accounts
        ],
        "billing_last_30_days": {
            "total_usd": str(bill_total.quantize(Decimal("0.01"))),
            "by_service": [
                {"service": svc, "cost_usd": str(Decimal(str(c or 0)).quantize(Decimal("0.01")))}
                for svc, c in bill_rows[:10]
            ],
        },
        "resources": res_summary,
        "latest_analysis_run": (
            {
                "data_source": latest_run.data_source,
                "completed_at": latest_run.completed_at.isoformat() if latest_run.completed_at else None,
                "summary": latest_run.unified_summary or {},
                "agent_steps": agent_logs,
            }
            if latest_run
            else None
        ),
        "recommendations": recs,
        "saved_reports": [
            {
                "title": r.title,
                "data_source": r.data_source,
                "created_at": r.created_at.isoformat(),
            }
            for r in report_rows
        ],
    }


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    actor: AuthPrincipal = Depends(authorize("read")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> dict:
    allowed, _ = await rate_limiter.allow(f"chat:{actor.org_id}", 30)
    if not allowed:
        raise HTTPException(429, "Too many questions. Please wait a moment.")

    org = actor.org_id

    accounts = (
        await db.scalars(
            select(CloudAccount)
            .where(CloudAccount.org_id == org)
            .order_by(CloudAccount.created_at.desc())
        )
    ).all()

    latest_run = await db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.org_id == org, AnalysisRun.status == "completed")
        .order_by(AnalysisRun.started_at.desc())
        .limit(1)
    )

    if groq_service.is_configured:
        ctx = await _build_workspace_context(db, org, list(accounts), latest_run)
        try:
            answer, _ = await asyncio.wait_for(
                groq_service.complete_json(
                    system_prompt=(
                        "You are the Nimbus Assistant inside a cloud cost optimization platform. "
                        "Answer the user's question naturally, clearly, and concisely using ONLY "
                        "the provided workspace_data from their PostgreSQL database. "
                        "You can summarize, compare, prioritize, explain forecasts, explain why "
                        "spend is high or recommendations are empty, and answer follow-up questions "
                        "about their cloud accounts, billing, resources, 6 agents, forecasts, "
                        "recommendations, and reports. Never invent numbers or resources not in "
                        "workspace_data. If data is missing (e.g., no sync or no analysis run yet), "
                        "say so clearly and tell the user which page to open. If the question is "
                        "completely unrelated to their cloud workspace (sports, weather, coding "
                        "homework, etc.), politely decline and redirect to cloud/report questions. "
                        "Also provide 2 to 4 short clickable follow-up suggestions."
                    ),
                    context_payload={
                        "question": payload.message,
                        "workspace_data": ctx,
                    },
                    response_schema=ChatAnswer,
                    max_tokens=700,
                ),
                timeout=18,
            )
            return {
                "topic": "llm",
                "source": "groq",
                "has_data": bool(accounts or latest_run),
                "reply": answer.reply.strip(),
                "suggestions": answer.suggestions or DEFAULT_SUGGESTIONS,
            }
        except (GroqUnavailableError, GroqValidationError, TimeoutError):
            pass

    intent = _match_intent(payload.message)

    if intent == "help":
        return {
            "topic": "help",
            "source": "postgres",
            "has_data": bool(accounts or latest_run),
            "reply": (
                "I answer questions strictly from your workspace's PostgreSQL data and agent runs—no external AI calls.\n\n"
                "You can ask me about:\n"
                "• Connected cloud accounts, regions, and sync status\n"
                "• Spending totals, top services, and anomalies\n"
                "• Resources (EC2, EBS, RDS, S3, ALB) and idle/oversized findings\n"
                "• Month-end forecast and budget risk\n"
                "• Optimization recommendations and estimated savings\n"
                "• Latest 6-agent analysis run and generated reports"
            ),
            "suggestions": DEFAULT_SUGGESTIONS,
        }

    if intent == "out_of_scope":
        return {
            "topic": "out_of_scope",
            "source": "postgres",
            "has_data": bool(accounts or latest_run),
            "reply": (
                "I can only answer questions about your connected cloud data, billing, resources, "
                "analysis agents, forecasts, recommendations, and generated reports."
            ),
            "suggestions": DEFAULT_SUGGESTIONS,
        }

    if intent == "accounts":
        if not accounts:
            return {
                "topic": "accounts",
                "source": "postgres",
                "has_data": False,
                "reply": "No cloud accounts are connected yet. Open Connect cloud or Cloud accounts to add a live AWS or simulation account.",
                "suggestions": ["Show my spend summary", "What can you answer?"],
            }
        lines = ["Connected cloud accounts:"]
        for a in accounts:
            synced = a.last_synced_at.strftime("%Y-%m-%d %H:%M UTC") if a.last_synced_at else "not synced yet"
            region = f" · {a.aws_region}" if a.aws_region else ""
            lines.append(f"• {a.name} ({a.provider.upper()} {a.mode}{region}) — {a.account_ref} · last synced {synced}")
        return {
            "topic": "accounts",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["Show my spend summary", "How many resources do I have?"],
        }

    if intent == "billing":
        since = datetime.now(timezone.utc).date() - timedelta(days=30)
        rows = (
            await db.execute(
                select(BillingRecord.service_name, func.sum(BillingRecord.cost_usd))
                .where(BillingRecord.org_id == org, BillingRecord.usage_date >= since)
                .group_by(BillingRecord.service_name)
                .order_by(func.sum(BillingRecord.cost_usd).desc())
            )
        ).all()
        if not rows:
            return {
                "topic": "billing",
                "source": "postgres",
                "has_data": False,
                "reply": "No billing records are stored yet. Sync a cloud account to load billing data.",
                "suggestions": ["List my cloud accounts"],
            }
        total = sum((Decimal(str(c or 0)) for _, c in rows), Decimal("0"))
        lines = [f"30-day cloud spend: {_money(total)}"]
        lines.append("Top services:")
        for svc, cost in rows[:5]:
            lines.append(f"• {svc}: {_money(cost)}")
        if latest_run and latest_run.unified_summary:
            b = latest_run.unified_summary.get("billing") or {}
            anomalies = b.get("anomalies") or []
            if anomalies:
                lines.append(f"Spending spikes detected in latest run: {len(anomalies)}")
        return {
            "topic": "billing",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["What is my forecast?", "Any savings recommendations?"],
        }

    if intent == "resources":
        res_rows = (
            await db.execute(
                select(Resource.resource_type, Resource.state, func.count())
                .where(Resource.org_id == org)
                .group_by(Resource.resource_type, Resource.state)
                .order_by(Resource.resource_type)
            )
        ).all()
        if not res_rows:
            return {
                "topic": "resources",
                "source": "postgres",
                "has_data": False,
                "reply": "No cloud resources are stored yet. Sync a cloud account first.",
                "suggestions": ["List my cloud accounts"],
            }
        by_type: dict[str, int] = defaultdict(int)
        total_res = 0
        for rtype, _, count in res_rows:
            by_type[rtype] += int(count)
            total_res += int(count)
        lines = [f"Total synced resources: {total_res}"]
        for rtype, count in sorted(by_type.items()):
            lines.append(f"• {rtype}: {count}")
        if latest_run and latest_run.unified_summary:
            mon = latest_run.unified_summary.get("monitoring") or {}
            lines.append(
                f"\nLatest monitoring findings: idle {mon.get('idle', 0)}, "
                f"oversized {mon.get('oversized', 0)}, unattached {mon.get('unattached', 0)}, "
                f"incomplete {mon.get('incomplete', 0)}."
            )
        return {
            "topic": "resources",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["Any savings recommendations?", "Show latest agent run"],
        }

    if intent == "forecast":
        if not latest_run or not latest_run.unified_summary:
            return {
                "topic": "forecast",
                "source": "postgres",
                "has_data": False,
                "reply": "No forecast is available yet. Open Analysis agents and click Run analysis to generate one.",
                "suggestions": ["List my cloud accounts", "Show my spend summary"],
            }
        f = latest_run.unified_summary.get("forecast") or {}
        reply = (
            f"Forecast for {f.get('month', 'next month')}:\n"
            f"• Predicted spend: {_money(f.get('predicted'))}\n"
            f"• Sensitivity range: {_money(f.get('low'))} – {_money(f.get('high'))}\n"
            f"• Organization budget: {_money(f.get('budget'))}\n"
            f"• Budget risk: {f.get('risk', 'unknown')}\n"
            f"• Model: {f.get('model', 'n/a')}"
        )
        return {
            "topic": "forecast",
            "source": "postgres",
            "has_data": True,
            "reply": reply,
            "suggestions": ["Any savings recommendations?", "Show my spend summary"],
        }

    if intent == "recommendations":
        if not latest_run:
            return {
                "topic": "recommendations",
                "source": "postgres",
                "has_data": False,
                "reply": "No analysis run exists yet. Open Analysis agents and click Run analysis first.",
                "suggestions": ["List my cloud accounts"],
            }
        recs = (
            await db.scalars(
                select(Recommendation)
                .where(
                    Recommendation.org_id == org,
                    Recommendation.analysis_run_id == latest_run.id,
                )
                .order_by(Recommendation.estimated_monthly_savings_usd.desc())
                .limit(5)
            )
        ).all()
        if not recs:
            return {
                "topic": "recommendations",
                "source": "postgres",
                "has_data": True,
                "reply": "The latest analysis run found 0 eligible savings recommendations for this account.",
                "suggestions": ["How many resources do I have?", "What is my forecast?"],
            }
        est_total = (latest_run.unified_summary or {}).get("estimated_monthly_usd", "0")
        lines = [f"Top recommendations (total estimated savings: {_money(est_total)}/mo):"]
        for i, r in enumerate(recs, 1):
            ev = r.evidence or {}
            res_name = ev.get("resource") or "resource"
            lines.append(
                f"{i}. {r.title} ({res_name}) — {_money(r.estimated_monthly_savings_usd)}/mo · {r.risk_level} risk"
            )
        return {
            "topic": "recommendations",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["What is my forecast?", "Show my spend summary"],
        }

    if intent == "agents":
        if not latest_run:
            return {
                "topic": "agents",
                "source": "postgres",
                "has_data": False,
                "reply": "No agent run has completed yet. Open Analysis agents and click Run analysis.",
                "suggestions": ["List my cloud accounts"],
            }
        logs = (
            await db.scalars(
                select(AgentRunLog)
                .where(
                    AgentRunLog.org_id == org,
                    AgentRunLog.analysis_run_id == latest_run.id,
                )
                .order_by(AgentRunLog.created_at.asc())
            )
        ).all()
        summary = latest_run.unified_summary or {}
        lines = [
            f"Latest analysis run ({latest_run.data_source}) completed at "
            f"{latest_run.completed_at.strftime('%Y-%m-%d %H:%M UTC') if latest_run.completed_at else 'n/a'}:",
            f"• Opportunities found: {summary.get('opportunities', 0)}",
            f"• Estimated savings: {_money(summary.get('estimated_monthly_usd'))}/mo",
        ]
        if logs:
            lines.append("Agent steps:")
            for l in logs:
                lines.append(f"• {l.agent_name.capitalize()}: {l.status} ({l.latency_ms} ms)")
        return {
            "topic": "agents",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["Any savings recommendations?", "What is my forecast?"],
        }

    if intent == "reports":
        reports = (
            await db.scalars(
                select(Report)
                .where(Report.org_id == org)
                .order_by(Report.created_at.desc())
                .limit(5)
            )
        ).all()
        if not reports:
            return {
                "topic": "reports",
                "source": "postgres",
                "has_data": False,
                "reply": "No saved reports yet. Open Reports to generate a snapshot report.",
                "suggestions": ["Show latest agent run", "Show my spend summary"],
            }
        lines = [f"Recent saved reports ({len(reports)} shown):"]
        for r in reports:
            lines.append(f"• {r.title} ({r.data_source}) — {r.created_at.strftime('%Y-%m-%d')}")
        return {
            "topic": "reports",
            "source": "postgres",
            "has_data": True,
            "reply": "\n".join(lines),
            "suggestions": ["Show latest agent run", "Any savings recommendations?"],
        }

    # summary / overview
    summary = (latest_run.unified_summary or {}) if latest_run else {}
    f = summary.get("forecast") or {}
    res_count = await db.scalar(
        select(func.count()).select_from(Resource).where(Resource.org_id == org)
    )
    report_count = await db.scalar(
        select(func.count()).select_from(Report).where(Report.org_id == org)
    )
    lines = [
        "Workspace summary:",
        f"• Connected cloud accounts: {len(accounts)}",
        f"• Synced resources: {res_count or 0}",
        f"• Saved reports: {report_count or 0}",
    ]
    if latest_run:
        lines.append(f"• Latest run opportunities: {summary.get('opportunities', 0)}")
        lines.append(f"• Estimated savings: {_money(summary.get('estimated_monthly_usd'))}/mo")
        if f.get("predicted"):
            lines.append(f"• Forecast ({f.get('month', 'next month')}): {_money(f.get('predicted'))} (risk: {f.get('risk', 'n/a')})")
    else:
        lines.append("• Analysis agents: no run completed yet.")
    return {
        "topic": "summary",
        "source": "postgres",
        "has_data": bool(accounts or latest_run),
        "reply": "\n".join(lines),
        "suggestions": DEFAULT_SUGGESTIONS,
    }
