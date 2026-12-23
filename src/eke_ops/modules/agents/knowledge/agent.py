"""A bounded LangGraph agent that searches authorized evidence and cites it."""

import re
from collections.abc import Callable
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from eke_ops.modules.agents.rag import ABSTAIN
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse, Citation
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.retrieval.ports import Retriever, SearchHit, SearchRequest

from .actions import Abstain, Action, Answer, Invalid, ReadDocument, Search
from .agent_result import AgentResult
from .agent_step import AgentStep
from .evidence import EvidenceLedger
from .planner_view import PlannerView

Planner = Callable[[PlannerView], Action]
ReadHits = Callable[[Principal, str], list[SearchHit]]
REFERENCE = re.compile(r"\[(S\d+)\]")


class AgentState(TypedDict):
    principal: Principal
    question: str
    top_k: int
    ledger: EvidenceLedger
    steps: list[AgentStep]
    tool_calls: int
    action: Action | None
    result: AgentResult | None


class KnowledgeAgent:
    """Plan, call a tool, repeat; stop on an answer, an abstention or a budget.

    Tool results are untrusted data. Tools act only as the calling principal, and
    the final answer may cite only evidence those tools returned in this run.
    """

    def __init__(
        self,
        retriever: Retriever,
        read_hits: ReadHits,
        planner: Planner,
        planner_name: str,
        max_tool_calls: int = 4,
        max_steps: int = 8,
    ) -> None:
        self.retriever = retriever
        self.read_hits = read_hits
        self.planner = planner
        self.planner_name = planner_name
        self.max_tool_calls = max_tool_calls
        self.max_steps = max_steps
        self.graph = self._compile()

    def _view(self, state: AgentState) -> PlannerView:
        return PlannerView(
            state["question"],
            tuple(state["steps"]),
            state["ledger"],
            self.max_tool_calls - state["tool_calls"],
        )

    def plan(self, state: AgentState) -> dict:
        action = self.planner(self._view(state))
        if isinstance(action, Invalid):
            state["steps"].append(AgentStep("invalid", error=action.reason[:200]))
        return {"action": action, "steps": state["steps"]}

    def route(self, state: AgentState) -> Literal["tool", "plan", "finish"]:
        action = state["action"]
        if isinstance(action, Answer | Abstain):
            return "finish"
        if len(state["steps"]) >= self.max_steps:
            return "finish"
        if isinstance(action, Invalid):
            return "plan"
        return "tool" if state["tool_calls"] < self.max_tool_calls else "finish"

    def tool(self, state: AgentState) -> dict:
        action, principal, ledger = state["action"], state["principal"], state["ledger"]
        try:
            if isinstance(action, Search):
                query = action.query.strip()[:300]
                hits = self.retriever.search(SearchRequest(principal, query, state["top_k"]))
                step = AgentStep("search", query=query, refs=tuple(ledger.add(hits)))
            else:
                hits = self.read_hits(principal, action.document_id)[:20]
                step = AgentStep(
                    "read_document", document_id=action.document_id, refs=tuple(ledger.add(hits))
                )
        except DocumentNotFound:
            step = AgentStep("read_document", document_id=action.document_id, error="not_found")
        except ValueError as exc:
            step = AgentStep("search", query=getattr(action, "query", None), error=str(exc)[:200])
        state["steps"].append(step)
        return {"steps": state["steps"], "tool_calls": state["tool_calls"] + 1}

    def finish(self, state: AgentState) -> dict:
        action, ledger = state["action"], state["ledger"]
        answer, cited, terminated = ABSTAIN, (), "abstained"
        if isinstance(action, Answer):
            refs = list(dict.fromkeys(REFERENCE.findall(action.text)))
            if not refs:
                terminated = "uncited_answer"
            elif not set(refs) <= set(ledger.hits):
                terminated = "invalid_citations"
            else:
                answer = action.text.strip()
                cited = tuple((ref, ledger.hits[ref]) for ref in refs)
                terminated = "answered"
        elif isinstance(action, Search | ReadDocument):
            terminated = "tool_budget"
        elif isinstance(action, Invalid):
            terminated = "step_budget"
        state["steps"].append(AgentStep("finish", detail={"terminated": terminated}))
        return {
            "result": AgentResult(
                answer,
                cited,
                tuple(state["steps"]),
                terminated,
                self.planner_name,
                tuple(ledger.chunk_ids()),
            )
        }

    def _compile(self):
        graph = StateGraph(AgentState)
        graph.add_node("plan", self.plan)
        graph.add_node("tool", self.tool)
        graph.add_node("finish", self.finish)
        graph.add_edge(START, "plan")
        graph.add_conditional_edges("plan", self.route)
        graph.add_edge("tool", "plan")
        graph.add_edge("finish", END)
        return graph.compile()

    def run(self, principal: Principal, question: str, top_k: int = 5) -> AgentResult:
        state = self.graph.invoke(
            {
                "principal": principal,
                "question": question,
                "top_k": top_k,
                "ledger": EvidenceLedger(),
                "steps": [],
                "tool_calls": 0,
                "action": None,
                "result": None,
            },
            {"recursion_limit": 4 * self.max_steps + 8},
        )
        return state["result"]

    def __call__(self, principal: Principal, request: AskRequest) -> AskResponse:
        """Adapt to the chat answer contract used by experiments."""
        result = self.run(principal, request.question, request.top_k)
        return to_ask_response(result, f"agent:{self.planner_name}")


def to_ask_response(result: AgentResult, mode: str) -> AskResponse:
    return AskResponse(
        answer=result.answer,
        citations=[
            Citation(
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                title=hit.title,
                version=hit.version,
                score=hit.score,
                version_id=hit.version_id,
                quote=hit.text,
                source_locations=hit.source_locations,
                reference=ref,
            )
            for ref, hit in result.cited
        ],
        answer_mode=mode,
    )
