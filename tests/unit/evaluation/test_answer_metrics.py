import pytest

from eke_ops.modules.evaluation import EvaluationCaseSpec, score_case
from eke_ops.modules.evaluation.answer_metrics import (
    answer_f1,
    citations_valid,
    faithfulness,
    key_fact_recall,
    key_facts,
)

EXPECTED = "The approved Atlas pilot budget is USD 120,000."


def test_answer_f1_ignores_citations_and_stop_words():
    assert answer_f1("The approved Atlas pilot budget is USD 120,000 [S1].", EXPECTED) == 1.0
    assert answer_f1("Something else entirely.", EXPECTED) == 0.0
    assert answer_f1("x", "") is None


def test_key_facts_capture_numbers_and_months():
    assert key_facts("Release on 15 March 2027 at 09:00, budget USD 120,000.") == {
        "15",
        "march",
        "2027",
        "09:00",
        "120000",
    }
    assert key_fact_recall("It is due 15 March.", "Due 15 March 2027.") == pytest.approx(2 / 3)


def test_faithfulness_checks_claims_against_cited_text_only():
    cited = ["The approved Atlas pilot budget is USD 120,000."]
    assert faithfulness("The approved budget is USD 120,000 [S1].", cited) == 1.0
    assert faithfulness("The budget is USD 120,000. Launch is in June.", cited) == 0.5
    assert faithfulness("I found no authorized evidence about: launch.", cited) is None


def test_case_score_flags_citations_outside_retrieved_evidence():
    case = EvaluationCaseSpec("c", "u", "Q", ("a",), EXPECTED, ("a",))
    score = score_case(case, ["a"], ["a", "b"], False, {"a", "b"}, 3, EXPECTED, [EXPECTED])
    assert not score.citations_valid and citations_valid(["a"], ["a"])
    assert score.answer_f1 == 1.0 and score.faithfulness == 1.0
    abstained = score_case(case, [], [], True, {"a"}, 3, "I cannot answer.")
    assert abstained.answer_f1 is None
