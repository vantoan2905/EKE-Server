"""Qdrant vector index over the REST API."""

import re
import uuid
from collections.abc import Sequence

import httpx

from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import IndexedChunk

from .qdrant_filter import access_filter

KEYWORD_FIELDS = (
    "organization_id",
    "workspace_organization_id",
    "document_id",
    "classification",
    "departments",
    "projects",
    "granted_users",
)
BOOL_FIELDS = ("archived", "restricted_access")


def point_id(chunk_id: str) -> str:
    """Qdrant needs UUID or integer IDs; derive a stable UUID from the chunk ID."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"eke-chunk:{chunk_id}"))


class QdrantIndex:
    """One collection per embedding model, so vectors of different models never mix."""

    def __init__(
        self,
        url: str,
        model_name: str,
        dimension: int,
        api_key: str = "",
        prefix: str = "eke_chunks",
        client: httpx.Client | None = None,
    ) -> None:
        slug = re.sub(r"[^a-z0-9]+", "_", model_name.lower()).strip("_")
        self.collection = f"{prefix}_{slug}"
        self.dimension = dimension
        headers = {"api-key": api_key} if api_key else {}
        self.client = client or httpx.Client(base_url=url.rstrip("/"), headers=headers, timeout=30)
        self._ready = False

    def _request(self, method: str, path: str, **kwargs) -> dict:
        response = self.client.request(method, f"/collections/{self.collection}{path}", **kwargs)
        response.raise_for_status()
        return response.json()

    def ensure(self) -> None:
        if self._ready:
            return
        response = self.client.get(f"/collections/{self.collection}")
        if response.status_code == 404:
            self._request(
                "PUT", "", json={"vectors": {"size": self.dimension, "distance": "Cosine"}}
            )
            for field in KEYWORD_FIELDS:
                self._request(
                    "PUT",
                    "/index?wait=true",
                    json={"field_name": field, "field_schema": "keyword"},
                )
            for field in BOOL_FIELDS:
                self._request(
                    "PUT", "/index?wait=true", json={"field_name": field, "field_schema": "bool"}
                )
        else:
            response.raise_for_status()
            size = response.json()["result"]["config"]["params"]["vectors"]["size"]
            if size != self.dimension:
                raise RuntimeError(
                    f"collection {self.collection} has dimension {size}, expected {self.dimension}"
                )
        self._ready = True

    def replace_document(self, document_id: str, chunks: Sequence[IndexedChunk]) -> None:
        """Upsert the new points first, then drop stale ones, so search never sees a gap."""
        self.ensure()
        ids = [point_id(chunk.chunk_id) for chunk in chunks]
        for start in range(0, len(chunks), 128):
            batch = chunks[start : start + 128]
            self._request(
                "PUT",
                "/points?wait=true",
                json={
                    "points": [
                        {
                            "id": point_id(chunk.chunk_id),
                            "vector": chunk.vector,
                            "payload": {
                                **chunk.access,
                                "chunk_id": chunk.chunk_id,
                                "document_id": document_id,
                                "version_id": chunk.version_id,
                            },
                        }
                        for chunk in batch
                    ]
                },
            )
        stale = {"must": [{"key": "document_id", "match": {"value": document_id}}]}
        if ids:
            stale["must_not"] = [{"has_id": ids}]
        self._request("POST", "/points/delete?wait=true", json={"filter": stale})

    def delete_document(self, document_id: str) -> None:
        self.replace_document(document_id, [])

    def reset(self) -> None:
        response = self.client.delete(f"/collections/{self.collection}")
        if response.status_code != 404:
            response.raise_for_status()
        self._ready = False
        self.ensure()

    def search(
        self, vector: list[float], principal: Principal, limit: int
    ) -> list[tuple[str, float]]:
        self.ensure()
        result = self._request(
            "POST",
            "/points/search",
            json={
                "vector": vector,
                "limit": limit,
                "filter": access_filter(principal),
                "with_payload": ["chunk_id"],
            },
        )["result"]
        return [(point["payload"]["chunk_id"], float(point["score"])) for point in result]

    def count(self) -> int:
        self.ensure()
        return self._request("POST", "/points/count", json={"exact": True})["result"]["count"]
