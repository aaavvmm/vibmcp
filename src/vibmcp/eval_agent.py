"""Three opt-in model routing probes."""

import argparse
import json

from .agent import run

CASES = [
    ("BPFI", 0.51, ["fault_manual", "review_manual"], ["BPFI", "置信度不足"]),
    ("normal", 0.88, ["spectrum_manual"], ["包络谱判读"]),
    ("BPFO", 0.60, ["fault_manual"], ["BPFO"]),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", required=True, action="store_true")
    parser.parse_args()
    exact = coverage = 0
    for v, c, expected, sections in CASES:
        result: dict = {"verdict": v, "confidence": c}
        refs = run(result, [])
        info = result["agent"]
        exact += int(info["mode"] == "model" and info["proposed"] == expected)
        coverage += int(
            len(refs) == len(sections)
            and all(s in h["section"] for s, h in zip(sections, refs, strict=True))
        )
        print(json.dumps({"case": v, "confidence": c, **info}), flush=True)
    print(json.dumps({"cases": len(CASES), "model_exact": exact, "final_coverage": coverage}))
    if exact != len(CASES) or coverage != len(CASES):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
