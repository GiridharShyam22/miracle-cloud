"""Only preset, non-tenant concepts are eligible for remote explanation."""

import asyncio
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from app.api.deps import authorize
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.schemas.dto import StrictModel
from app.services.authz_service import AuthPrincipal
from app.services.groq_service import (
    groq_service,
    GroqUnavailableError,
    GroqValidationError,
)

router = APIRouter(prefix="/assistant", tags=["Workspace help"])


class Topic(StrictModel):
    topic: Literal["budget", "savings", "forecast"]


class Explanation(StrictModel):
    explanation: str = Field(min_length=12, max_length=500, pattern=r"^[^<>$0-9]+$")


GLOSSARY = {
    "budget": "A monthly budget is a spending target. It does not stop cloud services or impose a hard spending limit.",
    "savings": "Potential savings are estimates. Verified savings require measured costs after an approved change and a comparable baseline.",
    "forecast": "A forecast projects spending from historical usage. Unusual activity or missing data can make that projection less reliable.",
}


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
