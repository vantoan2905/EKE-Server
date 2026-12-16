"""EKE Ops backend and console entry point."""


def main() -> None:
    """Start the API with the listener configured for this environment."""
    import uvicorn

    from eke_ops.core.config import settings

    host, port = settings.listener()
    uvicorn.run("eke_ops.main:app", host=host, port=port)
