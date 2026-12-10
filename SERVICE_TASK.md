# VibMCP Web 服务化任务书（合并原 RAG 任务 + FastAPI 层 + 部署）

> 目标：3-4 天，把 VibMCP 从"MCP 工具集"升级为"完整的 Web 服务"——
> FastAPI 暴露诊断与知识库检索 API，含存储/异常处理/测试/日志/Docker 部署。
> 这是双轨通用项目：后端面答"服务如何可靠运行"，Agent 面答"效果如何评测+工具如何开放"。
> **代码自己写，AI 只 review**（铁律不变）。

## 为什么要这个任务（面试叙事）

投三类岗（Python 后端 / AI 应用后端 / Agent 开发）共用这一个项目：
- 后端面：API 设计、异常处理、测试策略、日志、容器化部署
- Agent 面：MCP 与 REST 双协议暴露同一引擎、RAG 检索评测、证据溯源
- 通用："同一个诊断内核，三种暴露形态（CLI demo / MCP / REST）"——架构故事

原 `RAG_TOOL_TASK.md` 的 Day1/Day2（稀疏+稠密检索、recall@5/MRR 评测、kb 分块）
**原样并入本任务 Phase 1**，本文件不重复细节。

---

## Phase 1：RAG 检索工具（1-2 天）
按 `RAG_TOOL_TASK.md` 原计划执行：
- `kb/` 语料分块器（按 `## ` 章节）
- 稀疏检索（TF-IDF/n-gram，numpy）→ `data/kb_index.npz` 持久化
- 10 查询评测集 → recall@5 / MRR
- Day2：bge-small-zh 稠密检索 + 混合（α 扫描）+ 对比笔记 `对比.md`
- 产出：`src/vibmcp/kb.py`（独立模块，Phase 2 直接复用）

## Phase 2：FastAPI 服务层（1 天）

新建 `src/vibmcp/api.py`（独立于 server.py——MCP 和 REST 是两种暴露形态，共用内核）：

```
POST /v1/diagnose     body: {signal: [...] 或 sig_ref, fs, fr, machine}   → 诊断+证据链
GET  /v1/kb/search?q=…&top_k=4                                            → 手册检索（Phase 1）
GET  /v1/jobs/{job_id}                                                    → 诊断报告 JSON
GET  /healthz                                                             → 存活检查
```

要求：
- pydantic 请求/响应模型（类型注解已会，pydantic 是同类进阶）
- 异常 → HTTP 错误码映射（ValueError→400 / KeyError→404 / 兜底→500+日志）
- 结构化日志：JSON 行写文件（MCP 的 stderr 教训在此不复现——REST 没有协议通道问题，但格式统一）
- 依赖注入式内核复用：api.py import diagnose/kb，**不复制逻辑**

## Phase 3：测试 + 部署（1 天）

- pytest 接口测试（TestClient）：正常路径 / 400 / 404 / 500 各至少 1 条
- `Dockerfile`：python:3.12-slim + 安装 + uvicorn 启动；README 加"docker run 三行部署"
- （可选加分）`docker-compose.yml` 预留：服务 + 后续知识库更新 job
- CI 不变（pytest 会自动覆盖 api 测试）

---

## 简历写法（全部完成后才加，之前不写）

> `将诊断内核服务化：FastAPI REST API（pydantic 校验/异常映射）+ RAG 知识库检索（混合检索，recall@5=X）+ Docker 部署，同一内核三种暴露形态（CLI/MCP/REST）`

注意：recall@5 的数字**必须等评测跑出来才有**——没跑之前简历 RAG 措辞维持"了解 RAG 原理（开发中）"。

## 面试叙事（完成后解锁）

- 后端面："服务的可靠性来自四层：pydantic 入口校验、异常→错误码映射、pytest 接口测试、Docker 固定运行环境；日志是 JSON 行可接入采集。"
- Agent 面："同一个诊断内核，三种暴露形态——CLI demo、MCP（给 Agent 客户端）、REST（给业务系统）。形态变了，证据可溯源的内核没变。"
- RAG 面："检索评测定分块策略和检索方式——recall@5 从稀疏 X 到混合 Y，数字是我自己扫出来的。"

## 验收清单

- [ ] Phase 1：kb.py + search_manual（MCP 工具形态）+ 评测数字（recall@5/MRR + 对比.md）
- [ ] Phase 2：api.py 四端点 + pydantic + 异常映射 + JSON 日志
- [ ] Phase 3：接口测试 ≥6 条 + Dockerfile + README 部署三行
- [ ] 全库 ruff/mypy/pytest 门禁绿（CI 自动验证）
- [ ] 简历加 bullet（数字齐了才加）+ NOTES.md 同步

---

## Phase 4（可选扩展，2026-12-10 加入）：最小 Web UI + 全栈投递支撑

**触发条件**：Phase 1-3 全部完成 + 开始投"全栈"类岗位时才做。React/TypeScript 对零前端基础
是数天级学习任务，不排进当前周期。

分两步走，严格递增：
1. **静态页（半天，无构建工具）**：单文件 HTML+JS（fetch 调 REST API）——输入信号参数/查询词，
   展示诊断结论+证据链+手册检索结果。证明"会消费 API"，不引入 React 学习成本。
2. **React 版（仅当目标 JD 明确要求 React/TS）**：同页面用 React 重写 + TypeScript。产出
   "同一功能两种前端实现"的对比笔记——全栈面可讲"我按需选型，不为简历堆框架"。

## PostgreSQL 定位（回应博西家电类 JD 的 PG 要求）

当前用 SQLite（嵌入式、零运维、单机场景正确选择）。**PG 不进本任务**，但做三件事支撑面试：
1. README 写明迁移路径：schema 为标准 SQL，迁移工具用 Alembic，连接池用 SQLAlchemy engine
2. 面试话术："单机嵌入式场景 SQLite 是正确选型；多用户网络服务我会迁 PostgreSQL——
   我知道差异在连接池、并发写、迁移工具，迁移成本可控。"
3. 若目标 JD 明确要求 PG：在 Phase 2 加 SQLAlchemy ORM 层后再切 PG（半天），不裸切
