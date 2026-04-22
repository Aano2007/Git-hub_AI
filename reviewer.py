from __future__ import annotations

import os
from typing import Literal, Optional, TypedDict

from langgraph.graph import END, StateGraph


class ReviewState(TypedDict, total=False):
    diff: str
    llm_output: str
    markdown: str


def _get_llm():
    """
    Returns a LangChain chat model.

    Provider selection:
    - If REVIEWER_PROVIDER=anthropic -> ChatAnthropic
    - Else -> ChatOpenAI
    """
    provider = os.getenv("REVIEWER_PROVIDER", "openai").strip().lower()
    model = os.getenv(
        "REVIEWER_MODEL",
        "claude-3-5-sonnet-latest" if provider == "anthropic" else "gpt-4o-mini",
    )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=model, temperature=0)

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=model, temperature=0)


SYSTEM_PROMPT = """You are a senior software engineer doing a pull request review.

You will be given a git diff. Your job:
- Identify bugs, logic errors, security issues, and reliability problems.
- Suggest concrete improvements (edge cases, error handling, performance, readability).
- Call out risky changes and missing tests.

Rules:
- Be specific and actionable.
- If the diff is empty or not a diff, say so.
- Prefer bullet points and short sections.
"""


def analyze_diff(state: ReviewState) -> ReviewState:
    diff = (state.get("diff") or "").strip()
    llm = _get_llm()

    # Lazy import to avoid hard dependency in environments
    # that only run formatting or tests.
    from langchain_core.messages import HumanMessage, SystemMessage

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"Diff:\n\n{diff}"),
    ]

    result = llm.invoke(messages)
    content = getattr(result, "content", str(result))
    return {"llm_output": content}


def format_review(state: ReviewState) -> ReviewState:
    raw = (state.get("llm_output") or "").strip()
    diff = (state.get("diff") or "").strip()

    if not diff:
        md = "## Review\n\nNo diff provided.\n"
        return {"markdown": md}

    if not raw:
        md = "## Review\n\nNo model output.\n"
        return {"markdown": md}

    md = "\n".join(
        [
            "## Review",
            "",
            raw,
            "",
        ]
    )
    return {"markdown": md}


def _build_graph():
    graph = StateGraph(ReviewState)
    graph.add_node("analyze_diff", analyze_diff)
    graph.add_node("format_review", format_review)
    graph.set_entry_point("analyze_diff")
    graph.add_edge("analyze_diff", "format_review")
    graph.add_edge("format_review", END)
    return graph.compile()


_GRAPH = None


def review_diff(diff: str) -> str:
    """
    Run the 2-node LangGraph over a git diff and return Markdown.
    """
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = _build_graph()

    final_state = _GRAPH.invoke({"diff": diff})
    return (final_state.get("markdown") or "").strip()


__all__ = ["review_diff", "analyze_diff", "format_review"]

