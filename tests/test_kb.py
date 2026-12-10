# -*- coding: utf-8 -*-
"""kb.py 测试（Phase 1）—— 先写测试再实现（TDD 次序）

用法：实现 kb.py 的一个函数后，把对应 test 的 skip 标记去掉跑一遍。
评测集（recall 部分）：10 条查询 → 期望命中的小节关键词。
跑全量召回评测用 tests 末尾的 test_recall_eval（实现完成后启用）。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from vibmcp.kb import Chunk, load_kb, build_index, search

def _kb_implemented() -> bool:
    """kb.py 实现完成前自动跳过本文件全部测试（CI 保持绿）；实现后自动激活。"""
    import inspect
    from vibmcp import kb as kb_mod
    src = inspect.getsource(kb_mod)
    return "NotImplementedError" not in src

pytestmark = pytest.mark.skipif(not _kb_implemented(), reason="kb.py Phase 1 未实现")

KB_DIR = os.path.join(os.path.dirname(__file__), "..", "kb")


# ---------- 分块 ----------

def test_load_kb_chunks(tmp_path):
    (tmp_path / "t.md").write_text(
        "# 标题\n\n## 小节A\n内容A1\n内容A2\n\n## 小节B\n内容B\n", encoding="utf-8")
    chunks = load_kb(str(tmp_path))
    assert len(chunks) == 2
    assert chunks[0].section == "小节A"
    assert "内容A1" in chunks[0].text
    assert chunks[0].source == "t.md"


def test_load_kb_real_corpus():
    """真实语料可加载，块数 >= 15（三个文件约 20+ 小节）"""
    chunks = load_kb(KB_DIR)
    assert len(chunks) >= 15
    assert all(c.text.strip() for c in chunks)


# ---------- 索引与检索 ----------

def test_build_and_search_roundtrip(tmp_path):
    chunks = load_kb(KB_DIR)
    index = build_index(chunks)
    results = search("轴承温度过高怎么办", index, chunks, top_k=3)
    assert len(results) == 3
    assert all(r["score"] >= 0 for r in results)
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)  # 降序


def test_search_empty_query():
    chunks = load_kb(KB_DIR)
    index = build_index(chunks)
    assert search("", index, chunks) == []


# ---------- 召回评测（实现 search 后启用；10 条查询，期望命中关键词） ----------

EVAL_QUERIES = [
    ("轴承温度过高怎么办", "温度"),
    ("外圈故障频谱特征", "外圈"),
    ("内圈故障为什么有边带", "内圈"),
    ("保持架故障难检测的原因", "保持架"),
    ("振动幅值超标怎么处理", "振动"),
    ("润滑不良会怎样", "润滑"),
    ("新轴承就有冲击声", "安装"),
    ("变频器导致轴承损坏", "电蚀"),
    ("点蚀和剥落怎么区分", "点蚀"),
    ("采样率要多少", "采样"),
]


def _tmp_index_path():
    p = os.path.join(os.path.dirname(__file__), "..", "data", "kb_index_test")
    os.makedirs(p, exist_ok=True)
    return os.path.join(p, "index")


def test_recall_eval():
    """recall@5 与 MRR：目标 recall@5 >= 0.8（稀疏检索在该语料上的合理水位）。

    达不到就先分析失败查询（分块？分词？评分？），再调实现——这就是 RAG 评测的方法。
    """
    from vibmcp.kb import save_index, load_index

    chunks = load_kb(KB_DIR)
    index = build_index(chunks)
    save_index(index, chunks, _tmp_index_path())
    index2, chunks2 = load_index(_tmp_index_path())

    hits, rr, n = 0, 0.0, 0
    for query, expect in EVAL_QUERIES:
        results = search(query, index2, chunks2, top_k=5)
        n += 1
        for rank, r in enumerate(results, start=1):
            if expect in (r["section"] + r["text"]):
                hits += 1
                rr += 1.0 / rank
                break
    recall5 = hits / n
    print(f"recall@5={recall5:.0%}  MRR={rr / n:.2f}")
    assert recall5 >= 0.8, f"recall@5={recall5:.0%} 未达标——逐条分析失败查询再调实现"
