from pydantic import BaseModel


class DatasetIssueResponse(BaseModel):
    case_id: str
    code: str
    chunk_ids: list[str]
