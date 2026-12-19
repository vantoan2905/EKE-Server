from pydantic import BaseModel

from .workspace_summary import WorkspaceSummary


class IdentityResponse(BaseModel):
    user_id: str
    organization_id: str
    role: str
    departments: list[str]
    projects: list[str]
    capabilities: list[str]
    workspaces: list[WorkspaceSummary]
