import httpx
import pytest
from fastapi.testclient import TestClient
from vibmcp.eval_agent import CASES

from vibmcp import agent, synth
from vibmcp.api import app


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBMCP_OUT", str(tmp_path))
    monkeypatch.setenv("VIBMCP_KB_INDEX", str(tmp_path / "idx"))


@pytest.mark.parametrize(("v", "c", "tools", "sections"), CASES)
def test_routes(monkeypatch, v, c, tools, sections):
    monkeypatch.setattr(agent, "propose", lambda *_: (tools, 50))
    r = {"verdict": v, "confidence": c}
    refs = agent.run(r, [])
    assert r["agent"]["mode"] == "model"
    assert all(s in h["section"] for s, h in zip(sections, refs, strict=True))


@pytest.mark.parametrize(
    "proposal", [[], ["shell"], ["fault_manual"], ["review_manual", "fault_manual"]]
)
def test_reject(monkeypatch, proposal):
    monkeypatch.setattr(agent, "propose", lambda *_: (proposal, 0))
    r = {"verdict": "BPFI", "confidence": 0.5}
    assert len(agent.run(r, [])) == 2
    assert r["agent"]["reason"] == "policy_mismatch"


def test_optin_timeout(monkeypatch):
    def timeout(*args):
        raise httpx.ReadTimeout("secret")

    monkeypatch.setattr(agent, "propose", timeout)
    monkeypatch.delenv("VIBMCP_ENABLE_AGENT", raising=False)
    x, m = synth.synth_signal("BPFI", seed=0, snr_db=5)
    body = {"signal": x.tolist(), "fs": m["fs"], "fr": m["fr"], "agent": True}
    client = TestClient(app)
    assert client.post("/v1/diagnose", json=body).status_code == 403
    monkeypatch.setenv("VIBMCP_ENABLE_AGENT", "1")
    r = client.post("/v1/diagnose", json=body)
    assert r.status_code == 200 and "secret" not in r.text
    assert r.json()["agent"]["reason"] == "ReadTimeout"
    assert r.json()["verdict"] == "BPFI"
