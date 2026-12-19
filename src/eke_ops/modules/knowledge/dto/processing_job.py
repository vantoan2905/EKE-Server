from pydantic import BaseModel


class ProcessingJob(BaseModel):
    id: str
    document_id: str
    version_id: str
    status: str
    attempts: int = 0
    error: str | None = None
