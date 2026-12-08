"""Play a recorded real run (demo/record.py) back through the normal workflow, with a live approval step.

It has run_agent's signature, so process_workflow treats it like the agent: steps arrive through the same
callback, the approval gate waits for a real reviewer, and a rejection stops the run. Gaps between steps are
shortened (a real run takes about a minute) so a replay takes about 15 seconds before and after approval.
"""
import asyncio
import json
from datetime import datetime
from pathlib import Path

from models import AgentStep

HERE = Path(__file__).parent
RECORDINGS = {"approval": "replay_approval.json", "denial": "replay_denial.json"}
MAX_GAP, MIN_GAP = 2.2, 0.35


def load(name: str) -> dict:
    if name not in RECORDINGS:
        raise KeyError(name)
    return json.loads((HERE / RECORDINGS[name]).read_text())


def runner(recording: dict):
    async def replay_agent(_vertical_id, _provider, _form, callback, gate=None, stats=None, on_guard=None):
        last = 0.0
        for event in recording["guard_events"]:
            if on_guard:
                on_guard(event)
        for step in recording["steps"]:
            await asyncio.sleep(max(MIN_GAP, min(step["t"] - last, MAX_GAP)))
            last = step["t"]
            if step.get("approval_point"):
                if gate and not await gate("submit_authorization"):
                    return "The reviewer rejected the request, so nothing was submitted."
                continue
            fields = {k: v for k, v in step.items() if k != "t"}
            await callback(AgentStep(**{**fields, "timestamp": datetime.utcnow().isoformat()}))
        return recording["result"]
    return replay_agent
