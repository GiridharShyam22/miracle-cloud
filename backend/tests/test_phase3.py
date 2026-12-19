from unittest.mock import AsyncMock
from app.core.config import get_settings
from app.services.groq_service import groq_service, GroqUnavailableError
from app.api.v1.assistant import Explanation
from tests.test_foundation import owner


async def test_help_enforces_scope_and_minimizes_data(app_client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "test-placeholder")
    monkeypatch.setattr(settings, "groq_enable_help", True)
    mock = AsyncMock(
        return_value=(Explanation(explanation="A budget is a target."), "test")
    )
    monkeypatch.setattr(groq_service, "complete_json", mock)
    endpoint = "/api/v1/assistant/explain"
    assert (
        await app_client.post(endpoint, json={"topic": "budget"})
    ).status_code == 401
    a, _ = await owner(app_client)
    b, _ = await owner(app_client)
    headers = {"X-CSRF-Token": b["csrf"]}

    async def post(body, extra=None):
        return await app_client.post(
            endpoint, json=body, headers={**headers, **(extra or {})}
        )

    assert (
        await post({"topic": "budget"}, {"X-Organization-Id": a["org_id"]})
    ).status_code == 403
    assert (
        await post({"topic": "budget", "prompt": "private data"})
    ).status_code == 422
    assert not mock.called
    result = await post({"topic": "budget"})
    assert result.json() == {"explanation": "A budget is a target.", "source": "Groq"}
    assert list(mock.call_args.kwargs["context_payload"]) == ["definition"]
    mock.side_effect = GroqUnavailableError("offline")
    assert (await post({"topic": "budget"})).json()["source"] == "local"
