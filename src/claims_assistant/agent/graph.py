"""The triage graph: which node runs after which (docs/specs/agent-graph.md, section 1).

LangGraph's own retries and timeouts stay off: a retry would bill an LLM call again and break the
time limit of the spec.
"""

from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langsmith import tracing_context

from claims_assistant.agent import nodes
from claims_assistant.agent.context import TriageContext
from claims_assistant.agent.state import TriageInput, TriageOutput, TriageState

type TriageGraph = CompiledStateGraph[TriageState, TriageContext, TriageInput, TriageOutput]


async def _doubt(state: TriageState) -> Literal["review", "continue"]:
    return "review" if "review_reason" in state else "continue"


def build_graph() -> TriageGraph:
    graph = StateGraph(
        TriageState, TriageContext, input_schema=TriageInput, output_schema=TriageOutput
    )
    graph.add_node(nodes.validate_claim)
    graph.add_node(nodes.extract_facts)
    graph.add_node(nodes.look_up_policy)
    graph.add_node(nodes.apply_rules)
    graph.add_node(nodes.retrieve_clauses)
    graph.add_node(nodes.write_justification)
    graph.add_node(nodes.verify_citations)
    graph.add_node(nodes.close_case)
    graph.add_node(nodes.send_to_review)

    graph.add_edge(START, "validate_claim")
    for node, following in (
        ("validate_claim", "extract_facts"),
        ("extract_facts", "look_up_policy"),
        ("look_up_policy", "apply_rules"),
        ("apply_rules", "retrieve_clauses"),
        ("write_justification", "verify_citations"),
        ("verify_citations", "close_case"),
    ):
        graph.add_conditional_edges(
            node, _doubt, {"continue": following, "review": "send_to_review"}
        )
    # A failed search never causes a review (ADR-0008).
    graph.add_edge("retrieve_clauses", "write_justification")
    graph.add_edge("close_case", END)
    graph.add_edge("send_to_review", END)
    return graph.compile()


_GRAPH = build_graph()


async def triage(raw_claim: object, context: TriageContext) -> TriageOutput:
    """Take one claim to a closed case or to one pending review, with the steps followed.

    The errors in section 4 of the spec end in review. Any other exception is a bug and gets out.
    """
    # LangGraph would send the whole claim, personal data included, to LangSmith if the environment
    # asked for it. Traces will go to Langfuse (ADR-0013).
    with tracing_context(enabled=False):
        output = await _GRAPH.ainvoke({"raw_claim": raw_claim}, context=context, version="v2")
    return output.value
