# VibMCP — 项目上下文（每个会话自动加载）

## 项目是什么
工业振动信号诊断 MCP Server（11 个工具）。v0.2.0，CI 全绿（github.com/aaavvmm/vibmcp）。
核心数字：90/85/75/48% @ +5/0/-5/-10dB；harness 在 -10dB +5pp、+5dB 档 -2.5pp 单例取舍
（口径：**不说"全线不劣化"**，README 数字表为准）。

## 用户状态（重要——决定你的行为方式）
- 用户正处于**项目熟悉阶段**（面试备战）：精读 analysis/diagnose/harness、手写转化、被抽查
- **手写转化铁律**：用户练习时 AI 只 review，**绝不替写**
- 用户问"为什么 85% 不追求 95%" → 答"可解释性换精度的有意取舍（ADR-0001）"

## 当前任务（进行中）
**VibMCP Web 服务化**（2026-12-10 起主线，合并原 RAG 闭环与 FastAPI 两条线）：任务书 `SERVICE_TASK.md`。
- Phase 1：RAG 检索工具（按 `RAG_TOOL_TASK.md`，kb/ 语料已建）——search_manual 只检索不生成
- Phase 2：FastAPI 服务层 api.py（诊断/检索/报告/healthz 四端点，pydantic+异常映射+JSON 日志）
- Phase 3：接口测试 + Dockerfile
- 简历措辞纪律：RAG 数字没跑出来前，简历维持"了解 RAG 原理（开发中）"
- **开发顺序**：kb 分块器 → 稀疏检索 → 评测 → 稠密/混合 → api.py → 测试/Docker
- 原始 Day1/Day2 细节见 `RAG_TOOL_TASK.md`（phase 1 引用）

## 讲解要点（用户提问时引用）
- 包络谱三步（带通→希尔伯特→FFT，缺一不可）· 1/ln2=1.443 指数分布修正 · Wilson-Hilferty Gamma 修正
- harness 三道闸（switch_margin 防选择偏差 / 谱平均不投票 / 1.2× 裁决）
- nfft=8192 的取舍（细分辨率摊裙边污染背景假设——ADR-0003，有 85→52% 反例数据）
- MCP 协议细节：**工具日志必须走 stderr**（stdout 是 JSON-RPC 通道）
- 三次自我推翻：FFT 截断 / 投票→谱平均 / 背景修正三连（ADR-0002/0003）

## 硬约定
- **术语**：只用"开放集"，禁"开放世界"（kb/详解已统一，新增内容遵守）
- **NOTES.md 维护约定**：改代码必须同步 NOTES.md
- **语言**：中文
- RAG 开发遵守手写转化铁律（同上）
- 真实 CWRU .mat 数据评测 = 当前最大待验证项（诚实边界，主动说）

## 求职语境
两轨通用王牌（外企看可溯源诊断+工业场景，大厂看 MCP/评测/工程化）。
相关材料：`D:\本科\刘佳乐计算机科学与技术个人简历\`（简历/台账/面试六件套）。
