from collections.abc import Mapping
from typing import Any, Protocol


class AccessResource(Protocol):
    """Attributes needed to enforce document access policies."""

    organization_id: str
    workspace_organization_id: str
    classification: str
    departments: tuple[str, ...]
    projects: tuple[str, ...]


Resource = AccessResource | Mapping[str, Any]
