"""Translate the read policy into a Qdrant payload filter for candidate retrieval."""

from eke_ops.modules.identity.policy import Principal


def _scope(key: str, values: frozenset[str]) -> dict:
    """An empty scope is open to everyone; otherwise the principal needs a match."""
    conditions: list[dict] = [{"is_empty": {"key": key}}]
    if values:
        conditions.append({"key": key, "match": {"any": sorted(values)}})
    return {"should": conditions}


def access_filter(principal: Principal) -> dict:
    """Mirror `check_authorization` for document:read on the indexed payload.

    This only narrows candidates. Results are rechecked in PostgreSQL, so a stale
    or wrong payload can lose recall but cannot expose text.
    """
    return {
        "must": [
            {"key": "organization_id", "match": {"value": principal.organization_id}},
            {"key": "workspace_organization_id", "match": {"value": principal.organization_id}},
            {"key": "archived", "match": {"value": False}},
            {"key": "classification", "match": {"any": ["internal", "confidential"]}},
            _scope("departments", principal.departments),
            _scope("projects", principal.projects),
            {
                "should": [
                    {"key": "restricted_access", "match": {"value": False}},
                    {"key": "granted_users", "match": {"value": principal.user_id}},
                ]
            },
        ],
        "must_not": [
            {
                "must": [
                    {"key": "classification", "match": {"value": "confidential"}},
                    {"is_empty": {"key": "departments"}},
                ]
            }
        ],
    }
