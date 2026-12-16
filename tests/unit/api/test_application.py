from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings


def test_application_instances_do_not_share_connection_pools_or_services():
    config = Settings(env={"DATABASE_URL": "sqlite://"})
    first, second = EkeApplication(config), EkeApplication(config)
    assert first.state.services.engine is not second.state.services.engine
    assert first.state.services.chat is not second.state.services.chat
    with TestClient(first) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok", "database": "ok"}
        assert client.get("/health").status_code == 200
