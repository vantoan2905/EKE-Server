from dataclasses import dataclass


@dataclass(frozen=True)
class RoutePolicy:
    """Organization-level permission required before invoking an API operation."""

    action: str
    resource_type: str
    detail: str
    organization_parameter: str | None = None
