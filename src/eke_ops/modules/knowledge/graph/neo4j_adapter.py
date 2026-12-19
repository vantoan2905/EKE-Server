"""Neo4j projection bounded by PostgreSQL-authorized evidence on every read."""

from hashlib import sha256
from threading import Lock

import httpx

from .graph_edge import GraphEdge
from .graph_result import GraphResult


class Neo4jGraphAdapter:
    def __init__(self, base_url: str, username: str, password: str) -> None:
        self.endpoint = f"{base_url.rstrip('/')}/db/neo4j/query/v2"
        self.credentials = (username, password)
        self._schema_lock = Lock()
        self._schema_ready = False

    @staticmethod
    def _key(organization_id: str, identifier: str) -> str:
        return sha256(f"{organization_id}:{identifier}".encode()).hexdigest()

    def explore(self, organization_id: str, evidence: GraphResult) -> GraphResult:
        node_keys = {node.id: self._key(organization_id, node.id) for node in evidence.nodes}
        edges: dict[str, GraphEdge] = {
            self._key(organization_id, edge.model_dump_json()): edge for edge in evidence.edges
        }
        nodes = [
            {"key": node_keys[node.id], "kind": node.kind, "label": node.label}
            for node in evidence.nodes
        ]
        relationships = [
            {
                "key": key,
                "source": node_keys[edge.source],
                "target": node_keys[edge.target],
                "version_id": edge.version_id,
                "document_id": edge.document_id,
                "kind": edge.relationship,
            }
            for key, edge in edges.items()
        ]
        with httpx.Client(auth=self.credentials, trust_env=False, timeout=20) as client:
            with self._schema_lock:
                if not self._schema_ready:
                    self._query(
                        client,
                        """
                        CREATE CONSTRAINT eke_knowledge_node_key IF NOT EXISTS
                        FOR (node:EkeKnowledgeNode) REQUIRE node.key IS UNIQUE
                    """,
                        {},
                    )
                    self._query(
                        client,
                        """
                        CREATE CONSTRAINT eke_knowledge_edge_key IF NOT EXISTS
                        FOR ()-[edge:EKE_EVIDENCE]-() REQUIRE edge.key IS UNIQUE
                    """,
                        {},
                    )
                    self._schema_ready = True
            self._query(
                client,
                """
                UNWIND $nodes AS row
                MERGE (node:EkeKnowledgeNode {key: row.key})
                SET node.label = row.label, node.kind = row.kind
            """,
                {"nodes": nodes},
            )
            self._query(
                client,
                """
                UNWIND $edges AS row
                MATCH (source:EkeKnowledgeNode {key: row.source})
                MATCH (target:EkeKnowledgeNode {key: row.target})
                MERGE (source)-[edge:EKE_EVIDENCE {key: row.key}]->(target)
                SET edge.version_id = row.version_id,
                    edge.document_id = row.document_id, edge.kind = row.kind
            """,
                {"edges": relationships},
            )
            rows = self._query(
                client,
                """
                MATCH (source:EkeKnowledgeNode)-[edge:EKE_EVIDENCE]->(target:EkeKnowledgeNode)
                WHERE edge.key IN $edge_keys AND source.key IN $node_keys AND target.key IN $node_keys
                RETURN DISTINCT edge.key
            """,
                {"edge_keys": list(edges), "node_keys": list(node_keys.values())},
            )
            visible_nodes = self._query(
                client,
                """
                MATCH (node:EkeKnowledgeNode) WHERE node.key IN $keys RETURN DISTINCT node.key
            """,
                {"keys": list(node_keys.values())},
            )
        returned_nodes = {row[0] for row in visible_nodes}
        returned_edges = {row[0] for row in rows}
        return GraphResult(
            nodes=[node for node in evidence.nodes if node_keys[node.id] in returned_nodes],
            edges=[edge for key, edge in edges.items() if key in returned_edges],
        )

    def _query(self, client: httpx.Client, statement: str, parameters: dict) -> list:
        response = client.post(
            self.endpoint, json={"statement": statement, "parameters": parameters}
        )
        response.raise_for_status()
        body = response.json()
        if body.get("errors"):
            raise RuntimeError("Graph projection failed")
        return body.get("data", {}).get("values", [])
