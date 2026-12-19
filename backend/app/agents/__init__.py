"""Google ADK multi-agent orchestration for NimbusIQ."""

__all__ = [
    "Brief",
    "analyze",
    "build_analysis_adk_workflow",
    "build_nimbusiq_adk_workflow",
    "run_tenant_analysis_workflow",
]


def __getattr__(name: str):
    if name in __all__:
        from app.agents import workflow

        return getattr(workflow, name)
    raise AttributeError(name)
