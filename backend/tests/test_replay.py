"""Replay mode: a recorded real run goes through the normal workflow and still waits for a person (no LLM calls)."""
import asyncio
import sqlite3

import pytest

import main
from demo import replay
from models import WorkflowRequest, WorkflowStatus, WorkflowStatusResponse


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(main.db, "_conn", sqlite3.connect(":memory:", check_same_thread=False))
    monkeypatch.setattr(main.db, "save", lambda wf: None)
    monkeypatch.setattr(replay, "MAX_GAP", 0)
    monkeypatch.setattr(replay, "MIN_GAP", 0)


async def run(name: str, approve: bool):
    rec = replay.load(name)
    wid = f"replay-test-{name}-{approve}"
    main.store[wid] = WorkflowStatusResponse(workflow_id=wid, vertical_id="healthcare", ai_provider="groq",
                                             status=WorkflowStatus.pending, created_at="t", updated_at="t",
                                             form_data=rec["form_data"])
    task = asyncio.create_task(main.process_workflow(
        wid, WorkflowRequest(vertical_id="healthcare", form_data=rec["form_data"]), replay.runner(rec)))
    while wid not in main.approvals:
        await asyncio.sleep(0)
    assert main.store[wid].status == WorkflowStatus.awaiting_approval
    assert [s.tool_name for s in main.store[wid].steps if s.status.value == "done"] == [
        "Scanning Insurance Policy", "Analyzing Medical Records", "Completing Authorization Form"]
    main.approvals[wid]["approved"] = approve
    main.approvals[wid]["event"].set()
    await task
    return main.store.pop(wid)


def test_replay_waits_for_approval_then_finishes_with_the_appeal():
    wf = asyncio.run(run("denial", approve=True))
    assert wf.status == WorkflowStatus.submitted
    assert [s.tool_name for s in wf.steps if s.status.value == "done"][-1] == "Drafting Appeal Letter"
    assert wf.guard["order"][0] == "Scanning Insurance Policy"
    records = next(s for s in wf.steps if s.tool_name == "Analyzing Medical Records").data
    assert records["timeline"]["therapy"][0]["sessions"] == 10  # the review screen's timeline comes with it


def test_rejecting_a_replay_stops_it_before_submission():
    wf = asyncio.run(run("approval", approve=False))
    assert wf.status == WorkflowStatus.rejected
    assert "Submitting to Payer Portal" not in [s.tool_name for s in wf.steps]
