import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class EvaluationCaseSpec:
    id: str
    user_id: str
    question: str
    authorized_relevant_chunk_ids: tuple[str, ...]
    expected_answer: str
    expected_citation_chunk_ids: tuple[str, ...]


@dataclass(frozen=True)
class DatasetSnapshot:
    id: str
    version: int
    organization_id: str
    cases: tuple[EvaluationCaseSpec, ...]

    @property
    def checksum(self) -> str:
        """Fingerprint the cases so a run records exactly what it evaluated."""
        payload = {
            "id": self.id,
            "version": self.version,
            "organization_id": self.organization_id,
            "cases": [asdict(case) for case in sorted(self.cases, key=lambda case: case.id)],
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return "sha256:" + hashlib.sha256(encoded).hexdigest()
