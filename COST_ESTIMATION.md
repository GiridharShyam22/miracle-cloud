> Phase 3 update — The local React frontend uses FastAPI through a same-origin proxy. The only exposed model integration is opt-in Groq glossary help with a deterministic fallback. The agent workflow remains experimental and offline. Future pricing and quota assumptions below are unverified. No AWS service is activated.

# NimbusIQ — Cost Estimation (Free-First Strategy)

## Development Mode (Current)

| Component | Service | Cost |
|---|---|---|
| Database | Local PostgreSQL | $0 / month |
| Backend | Local FastAPI (`uvicorn`) | $0 / month |
| Frontend | Local Vite / React | $0 / month |
| Cloud Data | Simulated AWS provider | $0 / month |
| LLM Reasoning | Groq API Free Developer Tier (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`) + deterministic fallback | $0 / month (within free quota) |

## Cost & Quota Controls

- **Single shared client:** `groq_service.py` avoids redundant client overhead and logs per-model request/token counts.
- **Model fallback:** Uses `openai/gpt-oss-120b` by default and falls back to lighter `openai/gpt-oss-20b` on rate limits before degrading to deterministic Python output.
- **No silent upgrades:** NimbusIQ never automatically switches to paid LLM providers or paid cloud services.
- **Future Production Mode:** Managed Postgres, secret management, real AWS IAM roles, and higher LLM throughput will be estimated and approved explicitly before activation.
