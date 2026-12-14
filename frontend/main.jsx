import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  BookOpen,
  History,
  Upload,
  Play,
  Download,
  Search,
} from "lucide-react";
import sampleUrl from "./sample.json?url";
import "./style.css";

const names = {
  BPFI: "内圈故障",
  BPFO: "外圈故障",
  BSF: "滚动体故障",
  FTF: "保持架故障",
  normal: "正常",
};
async function api(path, data) {
  const r = await fetch(
    path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  const b = await r.json();
  if (!r.ok)
    throw Error(
      typeof b.detail === "string" ? b.detail : "请检查信号长度、采样率和转频",
    );
  return b;
}
function Wave({ x, fs }) {
  const step = Math.max(1, Math.ceil(x.length / 760));
  const peak = x.reduce((m, v) => Math.max(m, Math.abs(v)), 1e-10);
  let d = "";
  for (let i = 0; i < x.length; i += step) {
    const a = x.slice(i, i + step),
      u = (i * 760) / x.length;
    d +=
      "M" +
      u +
      " " +
      (100 - (92 * Math.max(...a)) / peak) +
      "V" +
      (101 - (92 * Math.min(...a)) / peak);
  }
  return (
    <>
      <svg className="wave" viewBox="0 0 760 200" preserveAspectRatio="none">
        <path d={d} stroke="#49e2c1" strokeWidth="1.25" />
      </svg>
      <div className="row">
        <small>0 ms</small>
        <small>归一化振幅 · {x.length} 点</small>
        <small>{fs > 0 ? ((1000 * x.length) / fs).toFixed(1) : "—"} ms</small>
      </div>
    </>
  );
}

function Evidence({ r }) {
  const [bin, setBin] = useState(null);
  if (!r.spectrum) return <p>旧报告未保存频谱与手册快照。</p>;
  const { hz, amplitude: y } = r.spectrum;
  const max = Math.max(...y) || 1;
  const end = hz.at(-1) || 1;
  const expected = r.char_freqs[r.verdict]?.hz;
  const index =
    bin !== null && bin < hz.length ? bin : y.indexOf(Math.max(...y));
  const path = y
    .map(
      (v, i) =>
        (i ? "L" : "M") + (hz[i] * 500) / end + " " + (150 - (145 * v) / max),
    )
    .join(" ");
  const refs = r.references;
  const status = r.review ? "低置信度，请复核" : "请结合工况核验";
  const summary =
    r.settings.machine.toUpperCase() +
    " · " +
    r.settings.fs +
    " Hz 采样 · " +
    r.settings.fr +
    " Hz 转频";
  const lines = [
    "VibMCP 轴承诊断报告",
    r.job_id,
    r.created_at,
    summary,
    names[r.verdict] + " · " + r.verdict + " · 规则置信度 " + r.confidence,
    status,
    ...r.notes,
    ...Object.entries(r.evidence).map(
      ([k, v]) =>
        k + " " + r.char_freqs[k].hz + " Hz · 谐波族得分 " + v.family_score,
    ),
    "手册依据（不作为实测证据）",
    ...refs.map(
      (h, i) =>
        "[" + (i + 1) + "] " + h.source + " / " + h.section + "\n" + h.text,
    ),
    ...(!refs.length ? ["无可核对引用"] : []),
    "执行记录",
    ...r.trace,
  ];
  return (
    <div className="audit">
      <h4>包络谱 · 相对幅值</h4>
      <svg
        aria-label="包络谱"
        viewBox="0 0 500 154"
        className="spectrum"
        onPointerMove={(e) => {
          const b = e.currentTarget.getBoundingClientRect();
          setBin(
            Math.round(((e.clientX - b.left) / b.width) * (hz.length - 1)),
          );
        }}
        onPointerLeave={() => setBin(null)}
      >
        <path d={path} stroke="#50e5cb" strokeWidth="1.6" fill="none" />
        {expected && expected <= end && (
          <path
            d={"M" + (expected * 500) / end + " 0v150"}
            stroke="#ffc362"
            strokeWidth="2"
            strokeDasharray="6 4"
          />
        )}
        <path d={"M" + (hz[index] * 500) / end + " 0v150"} stroke="white" />
      </svg>
      <div className="row">
        <small>0 Hz</small>
        <b>
          {hz[index].toFixed(1)} Hz · {((100 * y[index]) / max).toFixed(1)}%
        </b>
        <small>{end.toFixed(0)} Hz</small>
      </div>
      {expected && (
        <p>
          理论基频 {expected} Hz
          {expected <= end ? "（橙色虚线）" : "（超出图示范围）"}
        </p>
      )}
      <small>{summary}</small>
      <h4>自动执行记录</h4>
      {r.agent && (
        <details>
          <summary>
            {r.agent.mode === "model" ? "模型方案已采用" : "已回退到本地规则"} ·{" "}
            {r.agent.ms} ms
          </summary>
          <p>
            {r.agent.model} · {r.agent.tokens} tokens
          </p>
          <p>模型建议：{r.agent.proposed.join(" → ") || "无"}</p>
          <p>
            执行路径：{r.agent.executed.join(" → ")} {r.agent.reason}
          </p>
        </details>
      )}
      {r.trace.map((t) => (
        <p key={t}>{t}</p>
      ))}
      <b>{status}</b>
      <h4>手册依据</h4>
      {!refs.length && <p>无可核对引用，仅展示算法结果。</p>}
      {refs.map((h, i) => (
        <details key={h.chunk_id}>
          <summary>
            [{i + 1}] {h.section}
          </summary>
          <small>
            {h.source} · 相似度 {h.score}
          </small>
          <p>{h.text}</p>
        </details>
      ))}
      <a
        download={r.job_id + ".txt"}
        href={
          "data:text/plain;charset=utf-8," +
          encodeURIComponent(lines.join("\n\n"))
        }
      >
        <Download size={16} />
        导出诊断报告
      </a>
    </div>
  );
}
function App({ sample }) {
  const [agent, setAgent] = useState(false);
  const [tab, T] = useState(0),
    [input, I] = useState(sample),
    [file, F] = useState("合成样例 · BPFI"),
    [r, R] = useState(null),
    [hits, H] = useState(null),
    [q, Q] = useState("内圈故障"),
    [list, L] = useState([]),
    [offset, O] = useState(0),
    [err, E] = useState(""),
    [busy, B] = useState(false),
    [online, A] = useState(false);
  useEffect(() => {
    const ping = () =>
      fetch("/healthz")
        .then((r) => r.json())
        .then((b) => A(b.status === "ok"))
        .catch(() => A(false));
    ping();
    const id = setInterval(ping, 15000);
    return () => clearInterval(id);
  }, []);
  async function run(fn) {
    B(true);
    E("");
    try {
      await fn();
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  function history(n) {
    run(async () => {
      const b = await api("/v1/jobs?limit=11&offset=" + n);
      L(b.items);
      O(n);
      T(2);
      R(null);
    });
  }
  function search(term) {
    run(async () => {
      Q(term);
      T(1);
      H(null);
      H((await api("/v1/kb/search?q=" + encodeURIComponent(term))).results);
    });
  }
  function change(data) {
    I(data);
    R(null);
    E("");
  }
  const report = r && (
    <section>
      <div className="row">
        <b>诊断报告</b>
        <a
          download={r.job_id + ".json"}
          href={
            "data:application/json;charset=utf-8," +
            encodeURIComponent(JSON.stringify(r, null, 2))
          }
        >
          <Download size={16} /> JSON
        </a>
      </div>
      <h2>
        {names[r.verdict]} · {r.verdict}
      </h2>
      <small>
        规则置信度 {Math.round(100 * r.confidence)}% ·{" "}
        {new Date(r.created_at).toLocaleString()}
      </small>
      <h4>谐波族得分</h4>
      {Object.entries(r.evidence).map(([k, v]) => (
        <div key={k}>
          <div className="row">
            <span>
              {k} · {r.char_freqs[k].hz} Hz
            </span>
            {v.family_score}
          </div>
          <meter
            min="0"
            max={Math.max(
              1,
              ...Object.values(r.evidence).map((a) => a.family_score),
            )}
            value={Math.max(0, v.family_score)}
          />
        </div>
      ))}
      <Evidence key={r.job_id} r={r} />
      {r.notes.map((n) => (
        <p key={n}>{n}</p>
      ))}
      <button disabled={busy} onClick={() => search(names[r.verdict])}>
        <BookOpen />
        查阅手册
      </button>
    </section>
  );
  return (
    <>
      <header>
        <strong>
          <Activity />
          VibMCP
        </strong>
        <small>{online ? "● 服务在线" : "○ 等待服务"}</small>
      </header>
      <main>
        <nav>
          {[Activity, BookOpen, History].map((Icon, i) => (
            <button
              key={i}
              disabled={busy}
              className={i === tab ? "active" : ""}
              onClick={() => {
                E("");
                if (i === 2) history(0);
                else {
                  if (i === 0) R(null);
                  T(i);
                }
              }}
            >
              <Icon />
              {["诊断工作台", "工业手册", "历史记录"][i]}
            </button>
          ))}
        </nav>
        {err && <p role="alert">{err}</p>}
        {busy && <small>处理中…</small>}
        {tab === 0 && (
          <>
            <h1>轴承振动诊断</h1>
            <div className="grid">
              <section>
                <div className="row">
                  <b>时域波形</b>
                  <small>{file}</small>
                </div>
                <Wave x={input.signal} fs={input.fs} />
                <fieldset disabled={busy}>
                  {["fs", "fr"].map((k, i) => (
                    <label key={k}>
                      {i ? "转频" : "采样率"} Hz
                      <input
                        type="number"
                        step="any"
                        value={input[k]}
                        onChange={(e) =>
                          change({ ...input, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    轴承预设
                    <select
                      value={input.machine}
                      onChange={(e) =>
                        change({ ...input, machine: e.target.value })
                      }
                    >
                      {["cwru", "mfpt", "pu"].map((k) => (
                        <option key={k} value={k}>
                          {k.toUpperCase()}
                        </option>
                      ))}
                    </select>
                  </label>
                </fieldset>
                <div className="actions">
                  <label className="upload">
                    <Upload />
                    导入 CSV
                    <input
                      hidden
                      disabled={busy}
                      type="file"
                      accept=".csv,.txt"
                      onChange={(e) => {
                        const f = e.target.files[0];
                        e.target.value = "";
                        if (f)
                          run(async () => {
                            if (f.size > 24000000)
                              throw Error("文件超过 24 MB");
                            const rows = (await f.text()).trim().split(/\r?\n/);
                            const signal = rows.map(Number);
                            if (
                              rows.some((a) => !a.trim()) ||
                              signal.some((x) => !Number.isFinite(x)) ||
                              signal.length < 512 ||
                              signal.length > 1000000
                            )
                              throw Error(
                                "请使用 512 至 100 万行单列数字，无表头",
                              );
                            change({ ...input, signal });
                            F(f.name);
                          });
                      }}
                    />
                  </label>
                  <button
                    disabled={busy}
                    onClick={() => {
                      change(sample);
                      F("合成样例 · BPFI");
                    }}
                  >
                    恢复样例
                  </button>
                </div>
                <p>CSV 每行一个采样值，无表头。导入后请核实采样率与转频。</p>
                <label className="agent-switch">
                  <input
                    type="checkbox"
                    disabled={busy}
                    checked={agent}
                    onChange={(e) => {
                      setAgent(e.target.checked);
                      R(null);
                    }}
                  />
                  LangGraph 模型选路 · 可能计费
                </label>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      R(null);
                      R(await api("/v1/diagnose", { ...input, agent }));
                    })
                  }
                >
                  <Play />
                  开始诊断
                </button>
              </section>
              {report || (
                <section className="empty">
                  <Activity size={56} />
                  <h3>等待诊断</h3>
                  <p>使用样例或导入信号，查看故障类型、特征频率与谐波证据。</p>
                </section>
              )}
            </div>
          </>
        )}
        {tab === 1 && (
          <>
            <h1>工业手册</h1>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                search(q);
              }}
            >
              <input
                aria-label="检索词"
                value={q}
                onChange={(e) => {
                  Q(e.target.value);
                  H(null);
                }}
              />
              <button disabled={busy || !q.trim()}>
                <Search />
                检索
              </button>
            </form>
            {hits?.length === 0 && <p>没有匹配章节</p>}
            {hits?.map((h) => (
              <section key={h.chunk_id}>
                <small>
                  {h.source} · 相似度 {h.score}
                </small>
                <h3>{h.section}</h3>
                <p>{h.text.split("\n").slice(1).join("\n")}</p>
              </section>
            ))}
          </>
        )}
        {tab === 2 && (
          <>
            <h1>历史记录</h1>
            <div className="grid">
              <section>
                {!list.length && <p>暂无记录</p>}
                {list.slice(0, 10).map((a) => (
                  <button
                    className="job"
                    key={a.job_id}
                    disabled={busy}
                    onClick={() =>
                      run(async () => R(await api("/v1/jobs/" + a.job_id)))
                    }
                  >
                    {names[a.verdict]}
                    <small>
                      {new Date(a.created_at).toLocaleString()} ·{" "}
                      {a.job_id.slice(0, 6)}
                    </small>
                  </button>
                ))}
                <div className="actions">
                  <button
                    disabled={busy || !offset}
                    onClick={() => history(offset - 10)}
                  >
                    上一页
                  </button>
                  <button
                    disabled={busy || list.length < 11}
                    onClick={() => history(offset + 10)}
                  >
                    下一页
                  </button>
                </div>
              </section>
              {report}
            </div>
          </>
        )}
      </main>
    </>
  );
}
const root = createRoot(document.getElementById("root"));
root.render(<main>加载合成信号…</main>);
api(sampleUrl)
  .then((sample) => root.render(<App sample={sample} />))
  .catch(() => root.render(<main>样例加载失败，请刷新页面。</main>));
