"""Deterministic planner: one search per question part, then an extractive answer."""

import re

from .actions import Abstain, Action, Answer, Search
from .planner_view import PlannerView
from .question_parts import sentences, split_question, support

NOT_FOUND = "I found no authorized evidence about: {part}."
# Questions asking for a date, time or amount need a sentence with a number.
NUMERIC = re.compile(r"^(?:when|what time|how (?:much|many|long|often))\b", re.IGNORECASE)


class HeuristicPlanner:
    """A model-free baseline for the agent loop.

    It searches each clause of a compound question separately and cites, for each
    clause, the best sentence of the highest-ranked hit that contains most of the
    clause's focus words; for when or how-much questions the sentence must also
    contain a number. Clauses without such evidence are reported as unanswered.
    """

    name = "heuristic-2"

    def __init__(self, min_support: float = 0.75) -> None:
        self.min_support = min_support

    def __call__(self, view: PlannerView) -> Action:
        parts = split_question(view.question)
        searches = [step for step in view.steps if step.action == "search"]
        if len(searches) < len(parts) and view.tools_left > 0:
            return Search(parts[len(searches)].query)
        claims, missing = [], []
        for part, step in zip(parts, searches, strict=False):
            best = None
            numeric = NUMERIC.match(part.text) is not None
            for ref in step.refs:
                text = view.evidence.hits[ref].text
                if support(part.focus, text) < self.min_support:
                    continue
                candidates = [
                    item
                    for item in sentences(text)
                    if not numeric or any(character.isdigit() for character in item)
                ]
                if candidates:
                    sentence = max(candidates, key=lambda item: support(part.focus, item))
                    best = f"{sentence} [{ref}]"
                    break
            if best is None:
                missing.append(part.text)
            elif best not in claims:
                claims.append(best)
        missing.extend(part.text for part in parts[len(searches) :])
        if not claims:
            return Abstain()
        return Answer(" ".join([*claims, *(NOT_FOUND.format(part=part) for part in missing)]))
