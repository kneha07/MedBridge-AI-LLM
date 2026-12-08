"""Record a real agent run for the app's replay mode (showcase demos that must not depend on an API quota).

Run from backend/ (makes real LLM calls):
    python -m demo.record --scenario "Denial + Auto-Appeal" --out replay_denial.json
    python -m demo.record --scenario "Standard Approval" --out replay_approval.json

The patient is the uploaded FHIR sample "sample-pt-8-weeks.json". The approval gate auto-approves while
recording; in replay, a person approves at the same point. Every step is saved exactly as the app received
it, with its time offset, plus the guard's events and the agent's final message.
"""
import argparse
import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv("../.env")

import fhir_import
from agent_runner import run_agent
from verticals.healthcare import DEMO_DATA

HERE = Path(__file__).parent
SAMPLE = HERE.parent / "samples" / "sample-pt-8-weeks.json"


async def record(scenario: str, provider: str) -> dict:
    record_ = fhir_import.record_from_bundle(json.loads(SAMPLE.read_text()))
    s = fhir_import.summary(record_)
    form = {**DEMO_DATA, "patient_id": fhir_import.save_upload(record_, "recorder"), "patient_name": s["name"],
            "patient_dob": s["birth_date"], "diagnosis_code": s["suggested_diagnosis_code"],
            "treatment_description": "Lumbar spine MRI for chronic low back pain persisting after eight weeks of "
                                     "physical therapy and NSAIDs.", "demo_scenario": scenario}
    t0, steps, events, stats = time.monotonic(), [], [], {}

    async def cb(step):
        steps.append({"t": round(time.monotonic() - t0, 2), **json.loads(step.model_dump_json())})

    async def approve(_tool):
        steps.append({"t": round(time.monotonic() - t0, 2), "approval_point": True})
        return True

    result = await run_agent("healthcare", provider, form, cb, approve, stats, on_guard=events.append)
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b") if provider == "groq" else provider
    return {"recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "provider": provider, "model": model,
            "scenario": scenario, "form_data": form, "steps": steps, "guard_events": events, "stats": stats,
            "result": result}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="Denial + Auto-Appeal")
    ap.add_argument("--provider", default="groq")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rec = asyncio.run(record(a.scenario, a.provider))
    (HERE / a.out).write_text(json.dumps(rec, indent=1))
    done = [x["tool_name"] for x in rec["steps"] if x.get("status") == "done"]
    print(f"{a.out}: {len(done)} steps done in {rec['steps'][-1]['t']}s: {' > '.join(done)}; guard events {rec['guard_events']}")
