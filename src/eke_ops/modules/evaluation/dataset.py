import hashlib
import json
from dataclasses import asdict, dataclass

from .evaluation_case_spec import EvaluationCaseSpec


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
