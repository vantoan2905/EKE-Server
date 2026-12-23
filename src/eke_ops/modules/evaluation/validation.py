"""Check that a dataset's expectations are consistent with the access policy."""

from collections.abc import Callable

from eke_ops.modules.identity.policy import Principal

from .dataset import DatasetSnapshot
from .dataset_issue import DatasetIssue


def validate_dataset(
    dataset: DatasetSnapshot,
    find_principal: Callable[[str], Principal | None],
    readable_chunks: Callable[[Principal], frozenset[str]],
) -> list[DatasetIssue]:
    """Return problems that would make the dataset's metrics misleading.

    Expected evidence must be readable by the case user, and expected citations
    must be part of that evidence. A user from another tenant is a valid probe for
    cross-tenant leaks: it can read nothing here, so it must expect no evidence.
    """
    issues: list[DatasetIssue] = []
    seen: set[str] = set()
    for case in dataset.cases:
        if case.id in seen:
            issues.append(DatasetIssue(case.id, "duplicate_case"))
        seen.add(case.id)
        principal = find_principal(case.user_id)
        if principal is None:
            issues.append(DatasetIssue(case.id, "unknown_user"))
            continue
        readable = readable_chunks(principal)
        unreadable = tuple(
            chunk_id for chunk_id in case.authorized_relevant_chunk_ids if chunk_id not in readable
        )
        if unreadable:
            issues.append(DatasetIssue(case.id, "evidence_not_authorized", unreadable))
        uncited = tuple(
            chunk_id
            for chunk_id in case.expected_citation_chunk_ids
            if chunk_id not in case.authorized_relevant_chunk_ids
        )
        if uncited:
            issues.append(DatasetIssue(case.id, "citation_not_in_evidence", uncited))
    return issues
