"""Bounded LangGraph tool selection. No signal samples enter the model request."""

import os
import time
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

from .workflow import REVIEW_THRESHOLD, references


class State(TypedDict, total=False):
    verdict: str
    confidence: float
    proposed: list[str]
    expected: list[str]
    reason: str
    refs: list
    trace: list[str]
    tokens: int


def propose(verdict: str, confidence: float) -> tuple[list[str], int]:
    base = os.environ["ANTHROPIC_BASE_URL"].rstrip("/")
    model = os.environ["ANTHROPIC_MODEL"].split("[")[0]
    if not base.startswith("https://"):
        raise ValueError("HTTPS required")
    tools = [
        {
            "name": name,
            "description": desc,
            "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        }
        for name, desc in [
            ("fault_manual", "查故障手册，仅用于非 normal"),
            ("spectrum_manual", "查包络谱规范，仅用于 normal"),
            ("review_manual", "置信度小于 0.60 时额外调用，排在最后"),
        ]
    ]
    response = httpx.post(
        base + "/v1/messages",
        headers={
            "Authorization": "Bearer " + os.environ["ANTHROPIC_AUTH_TOKEN"],
            "anthropic-version": "2023-06-01",
        },
        json={
            "model": model,
            "max_tokens": 512,
            "tools": tools,
            "tool_choice": {"type": "any"},
            "messages": [
                {
                    "role": "user",
                    "content": f"轴承诊断 {verdict}，置信度 {confidence}。"
                    "一次调用全部适用工具，先查对应手册，低于0.60再查复核规范。不要输出文字。",
                }
            ],
        },
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()
    calls = [b for b in data["content"] if b["type"] == "tool_use"]
    if any(b.get("input") != {} for b in calls):
        raise ValueError("unexpected arguments")
    usage = data.get("usage", {})
    return [b["name"] for b in calls], usage.get("input_tokens", 0) + usage.get("output_tokens", 0)


def plan(state: State) -> dict:
    v, c = state["verdict"], state["confidence"]
    expected = ["spectrum_manual" if v == "normal" else "fault_manual"]
    if c < REVIEW_THRESHOLD:
        expected.append("review_manual")
    try:
        calls, tokens = propose(v, c)
        return {
            "expected": expected,
            "proposed": calls,
            "tokens": tokens,
            "reason": "" if calls == expected else "policy_mismatch",
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
        reason = type(e).__name__
        if isinstance(e, httpx.HTTPStatusError):
            reason += str(e.response.status_code)
        return {"expected": expected, "reason": reason, "proposed": [], "tokens": 0}


def execute(state: State) -> dict:
    trace: list[str] = []
    calls = state["expected"] if state["reason"] else state["proposed"]
    targets = {
        "spectrum_manual": "包络谱判读规范",
        "fault_manual": state["verdict"],
        "review_manual": "置信度不足的处置",
    }
    refs = references(dict(state), trace, [targets[c] for c in calls])
    return {"refs": refs, "trace": trace}


def fallback(state: State) -> dict:
    return execute(state)


def route(state: State) -> str:
    return "fallback" if state["reason"] else "tools"


builder = StateGraph(State)
builder.add_node("plan", plan)
builder.add_node("tools", execute)
builder.add_node("fallback", fallback)
builder.add_edge(START, "plan")
builder.add_conditional_edges("plan", route, {"fallback": "fallback", "tools": "tools"})
builder.add_edge("tools", END)
builder.add_edge("fallback", END)
graph = builder.compile()


def run(result: dict, trace: list) -> list:
    start = time.perf_counter()
    state: Any = graph.invoke(
        {"verdict": result["verdict"], "confidence": float(result["confidence"])}
    )
    reason = state["reason"]
    mode = "fallback" if reason else "model"
    result["agent"] = {
        "mode": mode,
        "reason": reason,
        "proposed": state["proposed"],
        "executed": state["expected"],
        "tokens": state["tokens"],
        "model": os.getenv("ANTHROPIC_MODEL", "").split("[")[0],
        "ms": round((time.perf_counter() - start) * 1000),
    }
    trace.append(
        "LangGraph · "
        + ("规则回退 " + reason if reason else "模型选路")
        + " · "
        + ", ".join(state["expected"])
    )
    trace.extend(state["trace"])
    return state["refs"]
