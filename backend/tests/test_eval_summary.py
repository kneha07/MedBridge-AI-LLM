"""The Evaluation tab's data: the committed summary is served and consistent (no LLM calls)."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

import main

SUMMARY = Path(__file__).parent.parent / "eval" / "dashboard.json"


def test_summary_is_served(monkeypatch):
    monkeypatch.setenv("MEDBRIDGE_AUTH", "off")
    res = TestClient(main.app).get("/api/eval/summary")
    assert res.status_code == 200
    assert res.json() == json.loads(SUMMARY.read_text())


def test_summary_is_internally_consistent():
    d = json.loads(SUMMARY.read_text())
    for chat_set in d["chat"].values():
        for cond in ("rag", "plain", "static"):
            for run in chat_set[cond]:
                assert 0 <= run["correct"] <= run["n_answerable"] and 0 <= run["handled"] <= run["n_unanswerable"]
    assert len(d["passage"]["k"]) == len(d["passage"]["document"]) == len(d["passage"]["passage"])
    assert all(p <= doc for p, doc in zip(d["passage"]["passage"], d["passage"]["document"]))  # a passage hit implies a document hit
    assert sum(c["current"] for c in d["chunks"]) == 1
    assert d["sources"] and all(s["file"].startswith("eval/results/") for s in d["sources"])
