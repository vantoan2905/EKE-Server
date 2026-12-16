from unittest.mock import Mock

from langchain_core.runnables import RunnableLambda

from eke_ops.modules.agents.rag import ABSTAIN, build_rag_graph
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import SearchHit


def principal():
    return Principal("u", "org", "Employee", frozenset(), frozenset())


def test_graph_quotes_authorized_hits_and_preserves_citations():
    retriever = Mock()
    retriever.search.return_value = [SearchHit("c1", "d1", "Title", 2, "Evidence", 0.7)]
    result = build_rag_graph(retriever).invoke(
        {"principal": principal(), "question": "what?", "top_k": 3}
    )
    assert result["answer"] == "Evidence [c1]"
    assert result["documents"][0].metadata["chunk_id"] == "c1"
    assert retriever.search.call_args.args[0].principal == principal()
    assert retriever.search.call_args.args[0].top_k == 3


def test_graph_abstains_without_invoking_generator():
    retriever = Mock()
    retriever.search.return_value = []
    generator = Mock()
    graph = build_rag_graph(retriever, RunnableLambda(generator))
    result = graph.invoke({"principal": principal(), "question": "unknown"})
    assert result["answer"] == ABSTAIN
    generator.assert_not_called()


def test_graph_accepts_injected_langchain_generator():
    retriever = Mock()
    retriever.search.return_value = [SearchHit("c1", "d1", "Title", 1, "evidence", 1.0)]
    generator = RunnableLambda(
        lambda data: f"Generated from {data['documents'][0].metadata['chunk_id']}"
    )
    result = build_rag_graph(retriever, generator).invoke(
        {"principal": principal(), "question": "what?"}
    )
    assert result["answer"] == "Generated from c1"
