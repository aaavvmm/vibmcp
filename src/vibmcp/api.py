"""REST 服务与 MCP 共用诊断及手册检索内核。"""

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import jobs, kb
from .workflow import analyze

app = FastAPI(
    title="VibMCP REST API",
    version="0.2.0",
    description="工业振动信号诊断服务——与 MCP Server 共用同一诊断内核",
)

log = logging.getLogger("vibmcp.api")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)


def _jlog(event: str, **kw) -> None:
    line = json.dumps({"event": event, "ts": round(time.time(), 3), **kw}, ensure_ascii=False)
    log.info(line)
    try:
        out = Path(os.getenv("VIBMCP_OUT", "output"))
        out.mkdir(parents=True, exist_ok=True)
        with (out / "api_log.jsonl").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        log.warning("Unable to write API log")


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    _jlog("validation_error", status=422, count=len(errors))
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception) -> JSONResponse:
    _jlog("internal_error", error=type(exc).__name__, status=500)
    return JSONResponse(status_code=500, content={"detail": "服务内部错误"})


class Summary(BaseModel):
    job_id: str
    created_at: str
    verdict: str
    confidence: float


class Report(Summary):
    model_config = ConfigDict(extra="allow")
    evidence: dict


class Hit(BaseModel):
    chunk_id: int
    source: str
    section: str
    text: str
    score: float


class SearchResponse(BaseModel):
    q: str
    results: list[Hit]


class History(BaseModel):
    items: list[Summary]
    limit: int
    offset: int


class DiagnoseRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    agent: bool = False
    signal: list[float] = Field(max_length=1000000, description="振动信号采样点")
    fs: float = Field(default=12000.0, gt=0, description="采样率 Hz")
    fr: float = Field(gt=0, description="转频 Hz")
    machine: str = Field(default="cwru", description="轴承预设 cwru/mfpt/pu")


# ---------- 端点 ----------


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/v1/diagnose", response_model=Report)
def run_diagnose(req: DiagnoseRequest) -> dict:
    t0 = time.perf_counter()
    try:
        x = np.asarray(req.signal, dtype=float)
        if x.size < 512:
            raise ValueError("signal 太短（<512 点），无法做谱分析")
        if np.all(x == x[0]):
            raise ValueError("恒定信号缺少振动信息")
        if req.agent and os.getenv("VIBMCP_ENABLE_AGENT") != "1":
            raise HTTPException(403, "未开启模型调用，请设置 VIBMCP_ENABLE_AGENT=1 后重启服务")
        r = analyze(x, req.fs, req.fr, machine=req.machine, agent=req.agent)
    except ValueError as e:
        _jlog("diagnose_error", error=str(e))
        raise HTTPException(status_code=400, detail=str(e)) from e
    job_id = uuid.uuid4().hex
    report = Report(
        job_id=job_id, created_at=datetime.now(timezone.utc).isoformat(), **r
    ).model_dump(mode="json")
    jobs.save(report)
    _jlog(
        "diagnose",
        job_id=job_id,
        verdict=r["verdict"],
        confidence=r["confidence"],
        ms=round((time.perf_counter() - t0) * 1000),
    )
    return report


@app.get("/v1/kb/search", response_model=SearchResponse)
def kb_search(q: str = Query(min_length=1), top_k: int = Query(default=4, ge=1, le=10)) -> dict:
    if not q.strip():
        raise HTTPException(status_code=400, detail="查询词为空")
    try:
        index, chunks = kb.manual_index()
    except (OSError, ValueError) as exc:
        _jlog("kb_unavailable", error=type(exc).__name__)
        raise HTTPException(503, "知识库暂不可用") from exc
    rs = kb.search(q, index, chunks, top_k=top_k)
    _jlog("kb_search", query_length=len(q), n=len(rs))
    return {"q": q, "results": rs}


@app.get("/v1/jobs/{job_id}", response_model=Report)
def get_job(job_id: str) -> dict:
    report = jobs.get(job_id)
    if report is None:
        raise HTTPException(status_code=404, detail="job 不存在")
    return report


@app.get("/v1/jobs", response_model=History)
def history(
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=2147483647)
) -> dict:
    return {"items": jobs.recent(limit, offset), "limit": limit, "offset": offset}


def main() -> None:
    """REST 服务入口（与 MCP 的 main 并列）：uvicorn vibmcp.api:app 或本文件直跑。"""
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("VIBMCP_PORT", "8000")))


if __name__ == "__main__":
    main()
