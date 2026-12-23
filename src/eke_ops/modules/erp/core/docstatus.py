from enum import IntEnum


class DocStatus(IntEnum):
    """ERPNext document lifecycle: drafts are editable, submitted documents are final."""

    DRAFT = 0
    SUBMITTED = 1
    CANCELLED = 2
