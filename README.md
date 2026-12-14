# VibMCP — 工业振动信号诊断 MCP Server

让任意 LLM Agent（Claude Code / Cursor / 任意 MCP 客户端）具备**可解释的轴承故障诊断能力**。

不是又一个 RAG 问答机器人：本项目把信号处理领域知识（包络解调、特征频率、证据融合）
封装成 MCP 工具集，LLM 负责编排与解释，物理引擎负责可审计的判定 —— 每个结论都能
溯源到包络谱上的具体频带。

## 亮点

- **物理证据融合诊断引擎**：谐波信噪比（harmonic prominence）+ 边带证据 + 峭度辅证
  加权融合，无需训练数据，输出置信度 + 完整证据链
- **自适应诊断 Harness**：置信度门控 → 共振带搜索 → 分段谱平均（Welch）→ 证据对比裁决，
  附完整决策轨迹（trace）。极端噪声（-10dB）下比单次诊断 有所提升，+5 dB 时由 90% 降至 88%（合成数据）
- **自闭环评测**：内置合成故障信号发生器（ground truth 已知），一条命令出准确率曲线：
  90% @ +5dB / 85% @ 0dB / 75% @ -5dB / 48% @ -10dB
- **应用外壳**：单文件 HTML 诊断报告（证据链表格 + 波形/包络谱图 base64 内嵌，
  可直接发给任何人）

## 快速开始

```bash
pip install -e .
# 一键演示(合成信号, 4 类 + harness 对照 + HTML 报告)
python demo/run_demo.py
```

### 接入 Claude Code / Cursor

```bash
claude mcp add vibmcp -- <项目路径>/.venv/Scripts/python -m vibmcp.server
```

然后对 Agent 说：

> 用 vibmcp 加载 synth:BPFI 信号，跑 harness 诊断，解释证据链，最后生成报告

Agent 会自主执行：`load_signal → run_harness → 解读 trace → generate_report`，
产出 `output/report_*.html`。

## REST 服务与部署

从仓库根目录运行，Python 3.10+。使用虚拟环境时先激活它。

~~~bash
python -m pip install -e ".[dev]"
python -m vibmcp.api
~~~

浏览器打开 http://127.0.0.1:8000/docs 可交互调用。也可使用 Docker Desktop 或启用 BuildKit 的 Docker。

~~~bash
docker build -t vibmcp:local .
docker run -d --name vibmcp -p 127.0.0.1:8000:8000 -v vibmcp-output:/app/output vibmcp:local
curl http://127.0.0.1:8000/healthz
~~~

首次启动等待健康检查通过。构建参数 PYTHON_IMAGE 可指向兼容的 Python 3.12 slim 镜像。

| 接口 | 用法 |
|---|---|
| GET /healthz | 检查进程存活，不探测磁盘或知识库 |
| POST /v1/diagnose | JSON 字段 signal（512 至 100 万个有限采样值）、fr（转频 Hz）、fs（默认 12000 Hz）、machine（默认 cwru，也支持 mfpt、pu） |
| GET /v1/jobs | 按写入顺序倒排，limit 默认 20，最大 100，offset 默认 0 |
| GET /v1/jobs/{job_id} | 返回诊断证据及 UTC 创建时间 |
| GET /v1/kb/search | q 为手册查询词，top_k 取 1 至 10，默认 4。只返回检索结果 |

启动后，在另一个装好项目的 Python 终端运行以下示例。重启服务后可用相同 job_id 回查。

~~~python
import httpx
from vibmcp.synth import synth_signal

x, meta = synth_signal("BPFI", seed=0, snr_db=5)
with httpx.Client(base_url="http://127.0.0.1:8000", timeout=20) as client:
    payload = {"signal": x.tolist(), "fr": meta["fr"], "fs": meta["fs"]}
    report = client.post("/v1/diagnose", json=payload).raise_for_status().json()
    print(report["job_id"], report["verdict"])
    print(client.get("/v1/kb/search", params={"q": "内圈故障"}).json())
~~~

短波形、恒定信号和未知预设返回 400，报告不存在返回 404，字段校验失败返回 422，手册不可用返回 503，意外异常返回 500。

- VIBMCP_OUT 默认 output，包含 jobs.sqlite3 和 api_log.jsonl。SQLite 保存报告，不保存原始波形。容器重建时复用同一个输出卷。
- VIBMCP_KB 默认 kb，VIBMCP_KB_INDEX 默认 data/kb_index（文件前缀）。首次检索生成索引，手册章节变更后重新构建。索引可重建，无需备份。
- 本地单进程演示，未设置用户认证或租户隔离。请仅绑定本机，所有能访问服务的人都可以查看历史记录。

## 工具清单（12 个）

| 工具 | 作用 |
|---|---|
| `list_signals` / `load_signal` | 数据获取（文件 / 内置合成信号） |
| `signal_stats` / `envelope_spectrum_tool` / `bearing_freqs` | 观察：时域指标、包络谱主峰、特征频率 |
| `diagnose_signal` | 单次物理证据融合诊断 |
| search_manual | 手册 TF-IDF 检索，返回来源、章节和匹配分数 |
| `run_harness` | 自适应诊断会话（门控/搜索/谱平均 + trace） |
| `compare_harness` / `run_evaluation` | 批量评测：baseline vs harness 对照、准确率曲线 |
| `synth_signal_tool` / `generate_report` | 合成信号生成 / HTML 报告 |

## 架构

```
MCP 客户端(LLM Agent)          Python 内核                 外壳
┌──────────────────┐   stdio   ┌──────────────────┐      ┌─────────────┐
│ 编排/解释/提问    │ ←──────→ │ server.py (12工具)│ ───→ │ HTML 报告    │
│ 按 docstring 决策 │          │ diagnose.py 引擎  │      │ (证据链+谱图)│
└──────────────────┘          │ harness.py 运行时 │      └─────────────┘
                              │ analysis/bearing  │
                              │ synth/loaders     │
                              └──────────────────┘
```

## 设计取舍

1. **包络解调前先共振带通**（2.5~3.5kHz）：轴承冲击激发结构共振，带外噪声会让
   包络谱被噪声包络淹没 —— Randall 教科书标准流程，实测从"故障谱线不可见"到"清晰可辨"。
2. **谐波信噪比而非绝对能量占比**：纯噪声的包络谱低频加权，绝对占比会让正常信号
   误报。每个谐波带与局部背景(±20Hz 窗中位数)对比，噪声底被同时归一。
3. **指数分布修正 1/ln2**：包络谱幅值服从指数分布，E[X]/median = 1.443。直接用
   中位数当背景会系统性低估 44%；分段谱平均后趋于 Gamma 分布，修正系数用
   Wilson-Hilferty 近似 `((1-1/9K))^-3` 解析求出。
4. **nfft=8192 而非全长 FFT**：实测细分辨率会把故障谱线经时基抖动/调制摊成裙边，
   污染背景窗的分布假设，prominence 反而失真 —— 频率分辨率 ≠ 检测灵敏度。
5. **Harness 升级用"谱平均"而非"投票"**：短段单票准确率不足 50% 时投票放大噪声；
   平均证据（Welch 思想）才是统计上正确的聚合方式。升级换带要求显著优势
   （switch_margin），防多候选取最大值的选择偏差。
6. **Harness 门控含矛盾检测**："结论 normal 但峭度>4"是弱故障被噪声淹没的信号，
   必须复核 —— 漏检的代价远大于多算几步。

## 评测

```
SNR +5dB: baseline 90%  harness 88%   (升级率 50%)
SNR  0dB: baseline 85%  harness 85%   (升级率 48%)
SNR -5dB: baseline 75%  harness 75%   (升级率 45%)
SNR -10dB: baseline 48% harness 52%   (升级率 42%)
```

复现：`compare_harness(n_per_class=8, snr_db=...)` 或 server 的 `run_evaluation`。

## 技术栈

Python 3.10+ · MCP SDK 2.x (stdio) · numpy/scipy (信号处理) · matplotlib (出图)
· 零训练数据、零 GPU 依赖

## 已知边界

- 诊断预设几何参数为 CWRU/MFPT/PU 三公开数据集的轴承，可用 `Z/d/D` 自定义
- 合成信号为单共振载波模型（3kHz），真实结构的共振搜索请依赖 harness 的频带扫描
- 置信度门控在 +5dB 下会多触发一次升级（-2.5pp 的单例翻错），取舍见 trace

## React 诊断工作台

先在根目录激活虚拟环境，按 REST 部署说明安装依赖并运行 python -m vibmcp.api。保持此终端运行，另开终端从仓库根目录执行以下命令（建议 Node.js 22.12+）。

~~~bash
cd frontend
npm ci
npm run dev
~~~

打开终端打印的本地地址（通常为 http://localhost:5173）。Vite 将 /healthz 和 /v1 转发到 127.0.0.1:8000。Dockerfile 仍独立部署 API。npm run build 生成 dist，部署静态文件时需配置同源 API 反向代理。

1. 点击“开始诊断”。样例由 synth_signal 生成，BPFI、seed=0、信噪比 +5 dB。波形按区间保留极值，后端收到完整采样序列。也可导入无表头单列 CSV，每行一个数字，手动核对采样率和转频。
2. 查看规则置信度、谐波族得分和特征频率，可下载 JSON。点击“查阅手册”用诊断标签检索，匹配度不代表故障概率。
3. 在“历史记录”查看 SQLite 中的报告。历史不保存原始波形。每次提交诊断都会新增记录。
4. 在 frontend 目录运行 node smoke.mjs 可复测。需要本机 Edge、根目录 .venv 和空闲端口 18746。测试使用独立临时目录。

## 从频谱到手册引用

1. 工作台提交信号后，api.py 调用 workflow.analyze。先在完整波形上做带通和包络解调，再做 8192 点 FFT。长信号的 FFT 只取解调后的前 8192 点，短信号补零。诊断和图表共用同一组频谱数据。
2. 图上显示 0 至 1000 Hz 范围内的频点，幅值按该范围内最大值归一化。白线默认指向最高点，移动指针可读数。橙色虚线表示预设几何和转频算出的理论基频，不能当成实际峰值。
3. workflow.references 按故障代码选择手册，正常结果查询包络谱判读规范。规则置信度低于 0.60 时追加复核章节。该阈值只用于演示分支，未经过现场标定。取 TF-IDF 前十条中标题包含目标的首条。无匹配则记录原因，手册不可用时仍返回物理诊断。
4. 前端 Evidence 组件展示执行记录、原文和出处。TXT 适合阅读，JSON 保留频点和幅值。历史报告从 SQLite 读取当次快照，修改手册不会改写旧报告。升级前的记录没有频谱与引用，需重新提交原信号才能获得。
5. 该流程由规则编排本地 Python 函数，不调用外部模型或 MCP 客户端。引用用于解释特征含义，不证明设备确有故障。样例为合成数据。

## 可选 LangGraph 手册选路

参考 [FaultLite-LLM](https://github.com/kustcl/FaultLite-LLM) 的轴承场景、[ReAct](https://github.com/langchain-ai/react-agent) 的图节点划分与 [AgentEvals](https://github.com/langchain-ai/agentevals) 的轨迹评测。这里使用单轮受限选路。

1. 默认离线。仅供可信本机使用。服务进程用环境变量配置 ANTHROPIC_BASE_URL（HTTPS 根地址，追加 /v1/messages）、ANTHROPIC_AUTH_TOKEN（Bearer）、ANTHROPIC_MODEL。密钥不要写入代码。设置 VIBMCP_ENABLE_AGENT=1 后重启服务，勾选模型选路，单次请求可能计费。只发送故障代码、分数和工具说明。
2. 跟读 workflow.analyze → agent.plan → route → tools 或 fallback。模型计划须严格匹配白名单、顺序和低分复核要求。异常或不匹配时回退。执行节点调用本地检索，物理结论不变。实际引用以章节快照为准。
3. tests/test_agent.py 使用模拟调用。python -m vibmcp.eval_agent --live 会直接发起三次计费请求，独立于服务开关。model_exact 统计模型原始方案完全匹配数，final_coverage 统计包含回退后的章节命中案例数。三条固定输入只验证连通、正常路径和边界。2026-12-14 联调记录：三条请求均返回 HTTP 400，单独排查确认 InvalidSubscription。有效模型响应 0 条，模型准确率不可计算。三条均触发规则回退，最终章节命中 3/3。评测命令退出码为 1。恢复订阅后需重测。
