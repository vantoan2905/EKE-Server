from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from eke_ops.infrastructure.auth.guard import authenticate, public


def test_new_routes_are_private_unless_marked_public():
    app = FastAPI(dependencies=[Depends(authenticate)])

    @app.get("/private")
    def private():
        return {"ok": True}

    @app.get("/public")
    @public
    def open_endpoint():
        return {"ok": True}

    with TestClient(app) as client:
        assert client.get("/private").status_code == 401
        assert client.get("/public").status_code == 200
