# -*- coding: utf-8 -*-
"""kb.py —— 知识库检索（Phase 1，SERVICE_TASK.md）

实现者：刘佳乐（手写转化任务，AI 只 review 不代写）
进度标记：每个函数实现完成后把 NotImplementedError 换成实现，并在函数上方加一行
`# DONE 2026-12-XX` 便于 review 定位。

接口契约（不要改签名——tests/test_kb.py 按此编写）：
  load_kb(kb_dir)                  -> list[Chunk]      读语料+分块
  build_index(chunks)              -> KBIndex          构建稀疏向量索引
  save_index(index, chunks, path)  -> None             持久化
  load_index(path)                 -> KBIndex          加载
  search(query, index, chunks, top_k) -> list[dict]    检索（降序）
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class Chunk:
    chunk_id: int      # 在 chunks 列表中的序号
    source: str        # 文件名，如 kb_故障特征频率.md
    section: str       # 小节标题（## 后的文字）
    text: str          # 该小节正文


@dataclass
class KBIndex:
    matrix: np.ndarray     # 形状 (n_chunks, 维度)，每行是一个 chunk 的向量
    vocab: dict            # 词元 -> 列号（稀疏检索用）


def tokenize(text: str) -> list[str]:
    """中文分词：参考 MemAgent retrieve.py 的 bigram 方案（双字组合+单字兜底）。
    也可自行设计。保持与 build_index/search 两处一致即可。"""
    raise NotImplementedError("TODO(你写)")


def load_kb(kb_dir: str) -> list[Chunk]:
    """读 kb_dir 下所有 .md 文件，按 '## ' 标题分块。

    要求：
    - 每个文件跳过一级标题（# 开头行）
    - 每个 '## ' 小节一个 Chunk（section=标题文字，text=小节正文，含标题行本身）
    - chunk_id 按"文件顺序×块顺序"全局递增
    - 空小节（无正文）跳过
    """
    raise NotImplementedError("TODO(你写)")


def build_index(chunks: list[Chunk]) -> KBIndex:
    """对每个 chunk 的 text 做向量化（字符 n-gram TF-IDF 或自设计方案），
    输出 KBIndex。要求：同一语料两次构建结果一致（无随机性）。"""
    raise NotImplementedError("TODO(你写)")


def save_index(index: KBIndex, chunks: list[Chunk], path: str) -> None:
    """index.matrix 存 .npz，chunks+vocab 存 .json（或自选格式）。
    要求：load_index(path) 后 search 结果与内存版完全一致。"""
    raise NotImplementedError("TODO(你写)")


def load_index(path: str) -> tuple[KBIndex, list[Chunk]]:
    """与 save_index 配对。"""
    raise NotImplementedError("TODO(你写)")


def search(query: str, index: KBIndex, chunks: list[Chunk],
           top_k: int = 5) -> list[dict]:
    """查询向量化 → 与每个 chunk 向量算相似度（余弦或点积）→ top_k 降序。

    返回元素结构：
      {"chunk_id": int, "source": str, "section": str, "text": str, "score": float}
    要求：score 降序；query 为空或全停用词时返回 []。
    """
    raise NotImplementedError("TODO(你写)")
