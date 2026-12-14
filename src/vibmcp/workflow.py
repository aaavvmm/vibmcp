"""按诊断结果选择检索目标，报告保存当次手册快照。"""

import numpy as np

from . import kb
from .analysis import envelope_spectrum, time_stats
from .diagnose import diagnose_from_spectrum

REVIEW_THRESHOLD = 0.6


def references(result: dict, trace: list, selected: list[str] | None = None) -> list:
    verdict = result["verdict"]
    targets = ["包络谱判读规范" if verdict == "normal" else verdict]
    if result["confidence"] < REVIEW_THRESHOLD:
        targets.append("置信度不足的处置")
    refs = []
    try:
        index, chunks = kb.manual_index()
        for target in targets if selected is None else selected:
            hits = kb.search(target, index, chunks, top_k=10)
            match = next((h for h in hits if target in h["section"]), None)
            if match:
                refs.append(match)
            trace.append(f"手册检索 · {target} · " + ("已引用" if match else "无匹配章节"))
    except (OSError, ValueError):
        trace.append("手册不可用，未补充新引用")
    return refs


def analyze(x: np.ndarray, fs: float, fr: float, machine: str, agent: bool = False) -> dict:
    freqs, sp = envelope_spectrum(x, fs)
    result = diagnose_from_spectrum(freqs, sp, fr, machine=machine, time_stats_=time_stats(x))
    trace = ["包络解调 · FFT 8192", f"物理诊断 · {result['verdict']}"]
    mask = freqs <= 1000
    result["spectrum"] = {"hz": freqs[mask].tolist(), "amplitude": sp[mask].tolist()}
    result["settings"] = {"fs": fs, "fr": fr, "machine": machine, "samples": len(x)}
    result["review"] = bool(result["confidence"] < REVIEW_THRESHOLD)
    if agent:
        from .agent import run

        result["references"] = run(result, trace)
    else:
        result["references"] = references(result, trace)
    result["trace"] = trace
    return result
