"""api.py 接口测试——正常路径/400/404/JSON 日志各覆盖。"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from fastapi.testclient import TestClient

from vibmcp import api, jobs, synth
from vibmcp.api import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBMCP_OUT", str(tmp_path))
    monkeypatch.setenv("VIBMCP_KB_INDEX", str(tmp_path / "idx" / "manual"))


def test_healthz():
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_diagnose_happy_path(tmp_path):
    """合成信号 → 诊断 verdict + job_id 可回查。"""
    x, m = synth.synth_signal("BPFI", seed=0, snr_db=5)
    payload = {"signal": [float(v) for v in x], "fs": m["fs"], "fr": m["fr"]}
    r = client.post("/v1/diagnose", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "BPFI"
    assert "BPFI" in body["references"][0]["section"]
    assert body["spectrum"]["hz"][1] == m["fs"] / 8192
    assert max(body["spectrum"]["amplitude"]) > 0
    assert 0 <= body["confidence"] <= 1
    # API 层断言结构正确性；谐波族数字由引擎层测试（test_diagnose_accuracy）负责
    assert set(body["evidence"]) == {"BPFI", "BPFO", "BSF", "FTF"}
    assert body["evidence"]["BPFI"]["sideband_score"] >= 0
    # 回查
    r2 = client.get(f"/v1/jobs/{body['job_id']}")
    assert r2.status_code == 200
    assert r2.json() == body
    assert (tmp_path / "jobs.sqlite3").is_file()
    assert jobs.get(body["job_id"]) == body
    line = json.loads((tmp_path / "api_log.jsonl").read_text(encoding="utf-8"))
    assert line["job_id"] == body["job_id"] and "signal" not in line


def test_diagnose_invalid_machine_400():
    r = client.post(
        "/v1/diagnose",
        json={"signal": [0.1, -0.1] * 2048, "fs": 12000, "fr": 30, "machine": "nope"},
    )
    assert r.status_code == 400


def test_diagnose_short_signal_400():
    r = client.post("/v1/diagnose", json={"signal": [0.1] * 100, "fs": 12000, "fr": 30})
    assert r.status_code == 400


def test_diagnose_validation_422():
    """pydantic 入口校验：缺字段/类型错 → 422"""
    r = client.post("/v1/diagnose", json={"fs": 12000, "fr": 30})
    assert r.status_code == 422


def test_kb_search_hit():
    r = client.get("/v1/kb/search", params={"q": "轴承温度过高怎么办"})
    assert r.status_code == 200
    results = r.json()["results"]
    assert results
    assert any("温度" in (x["section"] + x["text"]) for x in results)


def test_kb_search_blank_400():
    r = client.get("/v1/kb/search", params={"q": "  "})
    assert r.status_code == 400


def test_job_404():
    r = client.get("/v1/jobs/nope123")
    assert r.status_code == 404


def test_history():
    for job_id in ("a", "b", "c"):
        jobs.save(
            {"job_id": job_id, "created_at": "2026-12-12", "confidence": 0.8, "verdict": "normal"}
        )
    data = client.get("/v1/jobs?limit=1&offset=1").json()
    assert [row["job_id"] for row in data["items"]] == ["b"]
    assert client.get("/v1/jobs?limit=101").status_code == 422


def test_internal_error(monkeypatch, tmp_path):
    def fail(job_id):
        raise RuntimeError("private detail")

    monkeypatch.setattr(api.jobs, "get", fail)
    result = TestClient(app, raise_server_exceptions=False).get("/v1/jobs/abc")
    assert result.status_code == 500
    assert "private detail" not in result.text
    assert "internal_error" in (tmp_path / "api_log.jsonl").read_text(encoding="utf-8")


def test_missing_kb(monkeypatch, tmp_path):
    monkeypatch.setenv("VIBMCP_KB", str(tmp_path / "missing"))
    assert client.get("/v1/kb/search?q=test").status_code == 503


def test_manual_refresh(monkeypatch, tmp_path):
    monkeypatch.setenv("VIBMCP_KB", str(tmp_path))
    manual = tmp_path / "case.md"
    manual.write_text("## 温度\n轴承温度", encoding="utf-8")
    for _ in range(2):
        assert client.get("/v1/kb/search?q=温度").json()["results"]
    manual.write_text("## 振动\n轴承振动", encoding="utf-8")
    assert not client.get("/v1/kb/search?q=温度").json()["results"]


def test_nonfinite():
    r = client.post("/v1/diagnose", json={"signal": ["NaN"], "fr": 30})
    assert r.status_code == 422 and "NaN" not in r.text


def test_flat_signal():
    r = client.post("/v1/diagnose", json={"signal": [0.0] * 512, "fr": 30})
    assert r.status_code == 400
    assert not client.get("/v1/jobs").json()["items"]


def test_reference_routes(monkeypatch, tmp_path):
    from vibmcp.workflow import references

    trace = []
    assert len(references({"verdict": "normal", "confidence": 0.8}, trace)) == 1
    refs = references({"verdict": "BPFI", "confidence": 0.4}, trace)
    assert "置信度不足" in refs[1]["section"]
    assert not references({"verdict": "unknownxyz", "confidence": 0.8}, trace)
    monkeypatch.setenv("VIBMCP_KB", str(tmp_path / "absent"))
    assert not references({"verdict": "BPFI", "confidence": 0.4}, trace)
    assert "不可用" in trace[-1]
