"""Build graph facts from authorized published document evidence."""

from hashlib import sha256

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import (
    AuthorizationDenied,
    Principal,
    check_authorization,
    require_authorization,
)
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.knowledge.library_ports import OpenLibrary
from eke_ops.modules.knowledge.service.library_access import require_current_principal
from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation

from .graph_edge import GraphEdge
from .graph_node import GraphNode
from .graph_result import GraphResult
from .projection import GraphProjection

ENTITY_TYPES = {
    "customer": "organization",
    "client": "organization",
    "supplier": "organization",
    "seller": "organization",
    "vendor": "organization",
    "company": "organization",
    "organization": "organization",
    "person": "person",
    "employee": "person",
    "project": "project",
    "product": "product",
    "manufacturer": "organization",
}


class GraphService:
    def __init__(
        self,
        open_library: OpenLibrary,
        audit: AuditDecision,
        projection: GraphProjection | None = None,
    ) -> None:
        self.open_library = open_library
        self.audit = audit
        self.projection = projection

    def explore(self, principal: Principal, query: str = "", limit: int = 60) -> GraphResult:
        scope = DocumentScope(principal.organization_id, principal.organization_id)
        try:
            require_authorization(principal, "graph:read", scope)
        except AuthorizationDenied as exc:
            self.audit(principal, "graph:read", "graph", None, False, exc.reason)
            raise
        nodes: dict[str, GraphNode] = {}
        edges: list[GraphEdge] = []
        term = query.strip().casefold()
        matched_documents = 0
        with self.open_library() as repo:
            require_current_principal(repo, principal)
            candidates = [
                document
                for document in repo.list_for_organization(principal.organization_id)
                if check_authorization(principal, "graph:read", document)[0]
            ]
            for candidate in candidates:
                resource = repo.get(candidate.id)
                if (
                    resource is None
                    or not check_authorization(principal, "graph:read", resource)[0]
                ):
                    continue
                document = repo.library_document(resource.id)
                if document.current_version_id:
                    version = repo.version_access(resource.id, document.current_version_id)
                    if version is None or version.summary.status != "ready":
                        continue
                elif document.latest_version_id is not None:
                    continue
                identifier = f"document:{resource.id}"
                document_nodes = {
                    identifier: GraphNode(id=identifier, label=document.title, kind="document")
                }
                document_edges: list[GraphEdge] = []
                for project in sorted(set(resource.projects) & principal.projects):
                    self._connect(
                        document_nodes,
                        document_edges,
                        principal,
                        identifier,
                        document.current_version_id,
                        "project",
                        project,
                        "belongs_to",
                        f"Project: {project}",
                        [],
                    )
                for tag in document.tags[:15]:
                    self._connect(
                        document_nodes,
                        document_edges,
                        principal,
                        identifier,
                        document.current_version_id,
                        "tag",
                        tag,
                        "tagged",
                        tag,
                        [],
                    )
                if document.current_version_id:
                    detail = repo.version_detail(version)
                    for field in detail.fields[:30]:
                        kind = next(
                            (
                                value
                                for key, value in ENTITY_TYPES.items()
                                if key in field.name.split("_")
                            ),
                            None,
                        )
                        if kind is None or (
                            field.reviewed_value is not None and field.reviewed_value != field.value
                        ):
                            continue
                        locations = [
                            location
                            for location in detail.raw_source_locations
                            if location.start <= field.start and field.end <= location.end
                        ]
                        self._connect(
                            document_nodes,
                            document_edges,
                            principal,
                            identifier,
                            document.current_version_id,
                            kind,
                            field.value[:255],
                            field.name,
                            field.evidence,
                            locations,
                        )
                if term and not any(
                    term in node.label.casefold() for node in document_nodes.values()
                ):
                    continue
                nodes.update(document_nodes)
                edges.extend(document_edges)
                matched_documents += 1
                if matched_documents == limit:
                    break
            if self.projection:
                projected = self.projection.explore(
                    principal.organization_id, GraphResult(nodes=list(nodes.values()), edges=edges)
                )
                nodes = {node.id: node for node in projected.nodes}
                edges = projected.edges
        if term:
            matched = {node.id for node in nodes.values() if term in node.label.casefold()}
            edges = [edge for edge in edges if edge.source in matched or edge.target in matched]
            visible = matched | {
                endpoint for edge in edges for endpoint in (edge.source, edge.target)
            }
            nodes = {
                identifier: node for identifier, node in nodes.items() if identifier in visible
            }
        self.audit(principal, "graph:read", "graph", None, True, "filtered")
        return GraphResult(nodes=list(nodes.values()), edges=edges)

    @staticmethod
    def _connect(
        nodes: dict[str, GraphNode],
        edges: list[GraphEdge],
        principal: Principal,
        document_node: str,
        version_id: str | None,
        kind: str,
        label: str,
        relationship: str,
        evidence: str,
        locations: list[OCRSourceLocation],
    ) -> None:
        normalized = " ".join(label.casefold().split())
        if not normalized:
            return
        entity_id = sha256(f"{principal.organization_id}:{kind}:{normalized}".encode()).hexdigest()
        nodes.setdefault(entity_id, GraphNode(id=entity_id, label=label, kind=kind))
        edges.append(
            GraphEdge(
                source=document_node,
                target=entity_id,
                relationship=relationship,
                document_id=document_node.removeprefix("document:"),
                version_id=version_id,
                evidence=evidence,
                source_locations=locations,
            )
        )
