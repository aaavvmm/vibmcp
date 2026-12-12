"""kb.py —— 知识库检索（Phase 1，SERVICE_TASK.md）

接口契约：与 server.py 的 search_manual 工具和 tests/test_kb.py 对齐。
"""

import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Chunk:
    chunk_id: int  # 在 chunks 列表中的序号
    source: str  # 文件名，如 kb_故障特征频率.md
    section: str  # 小节标题（## 后的文字）
    text: str  # 该小节正文（含标题行）


@dataclass
class KBIndex:
    matrix: np.ndarray  # (n_chunks, n_vocab) L2 归一化 TF-IDF 行
    vocab: dict  # token -> 列号
    idf: np.ndarray  # (n_vocab,) 查询向量加权用


def tokenize(text: str) -> list:
    """中文 bigram + 单字兜底 + ascii 词（与 MemAgent retrieve.py 同源）。"""
    text = text.lower()
    out = re.findall(r"[a-z0-9]+", text)
    han = re.findall(r"[一-龥]", text)
    out += [a + b for a, b in zip(han, han[1:], strict=False)]
    out += han
    return out


def load_kb(kb_dir: str) -> list:
    """读 kb_dir 下所有 .md（按文件名排序），按 '## ' 标题分块。

    - 每个 '## ' 小节一个 Chunk（section=标题文字，text=标题行+正文）
    - 空小节跳过；chunk_id 按文件顺序全局递增
    """
    chunks = []
    files = sorted(f for f in os.listdir(kb_dir) if f.endswith(".md"))
    chunk_id = 0
    for fname in files:
        lines = (Path(kb_dir) / fname).read_text(encoding="utf-8").splitlines()
        cur_section: str | None = None
        cur_body: list[str] = []
        for line in lines:
            if line.startswith("## "):
                if cur_section is not None and any(t.strip() for t in cur_body):
                    chunks.append(
                        Chunk(
                            chunk_id,
                            fname,
                            cur_section,
                            "\n".join([cur_section] + cur_body).strip(),
                        )
                    )
                    chunk_id += 1
                cur_section, cur_body = line.lstrip("# ").strip(), []
            elif cur_section is not None:
                cur_body.append(line)
        if cur_section is not None and any(t.strip() for t in cur_body):
            chunks.append(
                Chunk(chunk_id, fname, cur_section, "\n".join([cur_section] + cur_body).strip())
            )
            chunk_id += 1
    return chunks


def build_index(chunks: list) -> KBIndex:
    """TF-IDF：行 = L2 归一化的 (tf × idf)，idf = ln(N/(1+df)) + 1。

    同一语料两次构建结果一致（无随机性）。
    """
    tok_lists = [tokenize(c.text) for c in chunks]
    vocab_list = sorted({t for toks in tok_lists for t in toks})
    vocab = {t: i for i, t in enumerate(vocab_list)}

    n = len(chunks)
    tf = np.zeros((n, len(vocab_list)))
    for i, toks in enumerate(tok_lists):
        for t in toks:
            tf[i, vocab[t]] += 1

    df = (tf > 0).sum(axis=0)
    idf = np.log(n / (1 + df)) + 1.0
    rows = tf * idf
    norm = np.linalg.norm(rows, axis=1, keepdims=True)
    norm[norm == 0] = 1.0
    rows = rows / norm
    return KBIndex(matrix=rows, vocab=vocab, idf=idf)


def save_index(index: KBIndex, chunks: list, path: str) -> None:
    """matrix+idf 存 .npz；vocab+chunks 存 .json（text 可读，便于排查）。"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    np.savez(path + ".npz", matrix=index.matrix, idf=index.idf)
    meta = {
        "vocab": index.vocab,
        "chunks": [
            {"chunk_id": c.chunk_id, "source": c.source, "section": c.section, "text": c.text}
            for c in chunks
        ],
    }
    with open(path + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


def load_index(path: str) -> tuple:
    """与 save_index 配对：返回 (KBIndex, chunks)。"""
    meta = json.loads(Path(path + ".json").read_text(encoding="utf-8"))
    with np.load(path + ".npz") as npz:
        index = KBIndex(matrix=npz["matrix"], vocab=meta["vocab"], idf=npz["idf"])
    chunks = [Chunk(m["chunk_id"], m["source"], m["section"], m["text"]) for m in meta["chunks"]]
    return index, chunks


def _vec(tokens: list, vocab: dict, idf: np.ndarray) -> np.ndarray:
    """token 序列 → idf 加权查询向量（L2 归一化）。空序列返回零向量。"""
    v = np.zeros(len(vocab))
    for t in tokens:
        if t in vocab:
            v[vocab[t]] += 1.0
    v = v * idf
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def search(query: str, index: KBIndex, chunks: list, top_k: int = 5) -> list:
    """查询 → 与各 chunk 余弦相似度 → top_k 降序。

    返回元素：{"chunk_id", "source", "section", "text", "score"}；
    query 为空或无有效词元时返回 []。
    """
    tokens = tokenize(query)
    if not tokens:
        return []
    q = _vec(tokens, index.vocab, index.idf)
    if np.linalg.norm(q) == 0:
        return []
    scores = index.matrix @ q  # 行已 L2 归一化 → 点积即余弦
    order = np.argsort(-scores)[:top_k]
    results = []
    for i in order:
        if scores[i] <= 0:
            break
        c = chunks[i]
        results.append(
            {
                "chunk_id": c.chunk_id,
                "source": c.source,
                "section": c.section,
                "text": c.text,
                "score": round(float(scores[i]), 4),
            }
        )
    return results


_index_lock = threading.Lock()


def manual_index() -> tuple[KBIndex, list[Chunk]]:
    """单进程内串行初始化；手册变更时重建缓存。"""
    root = os.environ.get("VIBMCP_KB", "kb")
    path = os.environ.get("VIBMCP_KB_INDEX", os.path.join("data", "kb_index"))
    with _index_lock:
        chunks = load_kb(root)
        if not chunks:
            raise ValueError("知识库没有有效章节")
        if os.path.isfile(path + ".npz") and os.path.isfile(path + ".json"):
            try:
                index, cached = load_index(path)
                if cached == chunks:
                    return index, chunks
            except (ValueError, KeyError, EOFError):
                pass
        index = build_index(chunks)
        save_index(index, chunks, path)
        return index, chunks
