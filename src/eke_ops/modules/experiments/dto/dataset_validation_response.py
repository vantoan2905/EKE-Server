from pydantic import BaseModel

from eke_ops.modules.evaluation import DatasetIssue, DatasetSnapshot


class DatasetIssueResponse(BaseModel):
    case_id: str
    code: str
    chunk_ids: list[str]


class DatasetValidationResponse(BaseModel):
    dataset_id: str
    version: int
    checksum: str
    cases: int
    valid: bool
    issues: list[DatasetIssueResponse]

    @classmethod
    def of(
        cls, dataset: DatasetSnapshot, issues: list[DatasetIssue]
    ) -> "DatasetValidationResponse":
        return cls(
            dataset_id=dataset.id,
            version=dataset.version,
            checksum=dataset.checksum,
            cases=len(dataset.cases),
            valid=not issues,
            issues=[
                DatasetIssueResponse(case_id=i.case_id, code=i.code, chunk_ids=list(i.chunk_ids))
                for i in issues
            ],
        )
