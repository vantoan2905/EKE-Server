"""Actions a planner can choose. Only these two tools exist; no user or tenant arguments."""

from .abstain_action import Abstain
from .answer_action import Answer
from .invalid_action import Invalid
from .read_document_action import ReadDocument
from .search_action import Search

Action = Search | ReadDocument | Answer | Abstain | Invalid

__all__ = ["Abstain", "Action", "Answer", "Invalid", "ReadDocument", "Search"]
