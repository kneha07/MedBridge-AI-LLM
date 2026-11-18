"""Agent trajectory evaluation (needs a provider API key, e.g. GROQ_API_KEY in ../.env).

Run from backend/:  python -m eval.agent_eval --provider groq --runs 5
                    python -m eval.agent_eval --provider groq --runs 3 --patients all --out agent_groq_guard.json
Checks per run: expected tool sequence (the human-approval gate auto-approves here), no tool
errors, what the step-order guard did (refused calls, nudges, steps still missing), whether the
records step found the patient, and, for the denial scenario, that the appeal cites a retrieved
policy document. --patients all adds the three uploaded FHIR sample patients to the MIMIC demo patient.
"""
import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

load_dotenv("../.env")

import fhir_import
from agent_runner import run_agent
from verticals import healthcare
from verticals.healthcare import DEMO_DATA

RATE_LIMIT_RETRIES = 4
SAMPLES = Path(__file__).resolve().parent.parent / "samples"
UPLOADS = {"sample-pt-8-weeks.json": "Upload: PT 8 weeks", "sample-no-therapy.json": "Upload: no therapy",
           "sample-opioid-history.json": "Upload: opioid history"}


def patients(which: str) -> dict:
    """label -> form fields for the patient. Uploads go through the same path as the app's upload endpoint."""
    out = {"MIMIC demo patient": {}}
    if which == "all":
        for name, label in UPLOADS.items():
            record = fhir_import.record_from_bundle(json.loads((SAMPLES / name).read_text()))
            s = fhir_import.summary(record)
            out[label] = {"patient_id": fhir_import.save_upload(record, "eval"), "patient_name": s["name"],
                          "patient_dob": s["birth_date"], "diagnosis_code": s["suggested_diagnosis_code"] or DEMO_DATA["diagnosis_code"]}
    return out

BASE = ["Scanning Insurance Policy", "Analyzing Medical Records", "Completing Authorization Form",
        "Submitting to Payer Portal", "Tracking Authorization"]
SCENARIOS = {
    "Standard Approval": BASE,
    "Denial + Auto-Appeal": BASE + ["Drafting Appeal Letter"],
}


async def one_run(provider: str, scenario: str, patient: dict | None = None) -> dict:
    steps, records, stats, events = [], {}, {}, []

    async def cb(step):
        if step.status.value == "done":
            steps.append(step.tool_name)
            if step.tool_name == "Analyzing Medical Records":
                records.update(step.data or {})

    form = {**DEMO_DATA, **(patient or {}), "demo_scenario": scenario}
    async def auto_approve(_tool):
        return True

    err, attempts = None, 0
    while True:
        attempts += 1
        try:
            await run_agent("healthcare", provider, form, cb, auto_approve, stats, on_guard=events.append)
            err = None
        except Exception as e:  # rate limits, malformed tool calls, ...
            err = str(e)[:300]
        # A per-minute rate limit says nothing about the agent: wait for the window and run it again from the start.
        if err and "429" in err and attempts < RATE_LIMIT_RETRIES:
            await asyncio.sleep(65)
            steps.clear(); records.clear(); stats.clear(); events.clear()
            continue
        break
    return {"attempts": attempts, "ok_sequence": steps == SCENARIOS[scenario], "steps": steps, "error": err,
            "patient_found": records.get("patient_found"), "refused": stats.get("refused_calls", 0),
            "nudges": stats.get("nudges", 0), "missing": stats.get("missing_steps", []),
            "guard_events": [e["kind"] for e in events], "guard_detail": events}


async def appeal_cites_policy() -> dict:
    """draft_appeal should cite a retrieved policy document, not an invented one."""
    r = await healthcare.execute_tool("draft_appeal", {"patient_name": "Test Patient", "treatment_type": "MRI",
                                                       "insurance_provider": "Aetna"})
    return {"cited": bool(r.get("policy_citations")), "citations": r.get("policy_citations")}


def _summarize(results: list[dict]) -> dict:
    n = len(results)
    return {
        "runs": n,
        "success_rate": sum(r["ok_sequence"] for r in results) / n,
        "errors": sum(r["error"] is not None for r in results),
        "sequences": Counter(" > ".join(r["steps"]) for r in results).most_common(3),
        "patient_found": sum(bool(r["patient_found"]) for r in results),
        "guard": {"refused_calls": sum(r["refused"] for r in results), "nudges": sum(r["nudges"] for r in results),
                  "runs_with_guard_events": sum(bool(r["guard_events"]) for r in results),
                  "runs_ending_incomplete": sum(bool(r["missing"]) for r in results)},
    }


async def main(provider: str, runs: int, which: str = "demo", out: str | None = None, only: str | None = None,
               pause: float = 0):
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b") if provider == "groq" else os.getenv(
        "BEDROCK_MODEL_ID" if provider == "bedrock" else "CLAUDE_MODEL", provider)
    summary, detail = {}, []
    pts = patients(which)
    for scenario in [s for s in SCENARIOS if not only or s == only]:
        results = []
        for label, patient in pts.items():
            for _ in range(runs):
                r = await one_run(provider, scenario, patient)
                await asyncio.sleep(pause)
                results.append({**r, "patient": label})
                print(f"{scenario} | {label} | ok={r['ok_sequence']} refused={r['refused']} nudges={r['nudges']}"
                      f" err={r['error']}", flush=True)
        summary[scenario] = _summarize(results)
        summary[scenario]["by_patient"] = {label: _summarize([r for r in results if r["patient"] == label]) for label in pts}
        detail += [{**r, "scenario": scenario} for r in results]
    summary["appeal_citation_check"] = await appeal_cites_policy()
    summary["meta"] = {"provider": provider, "model": model, "runs_per_patient": runs, "patients": list(pts)}
    print(json.dumps({k: v for k, v in summary.items()}, indent=2))
    if out:
        path = Path(__file__).parent / "results" / out
        if only and path.exists():  # re-ran one scenario: keep the other scenario's results from the earlier run
            old = json.loads(path.read_text())
            detail = [r for r in old.get("runs_detail", []) if r["scenario"] != only] + detail
            summary = {**old, **summary, "meta": {**old.get("meta", {}), **summary["meta"],
                                                   "rerun": f"{only} re-run with rate-limit waits"}}
        path.write_text(json.dumps({**summary, "runs_detail": detail}, indent=1))
        print(f"Wrote {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="groq")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--patients", choices=["demo", "all"], default="demo")
    ap.add_argument("--out", help="also save the summary and every run to eval/results/<name>")
    ap.add_argument("--scenario", choices=list(SCENARIOS), help="run only this scenario (merged into --out)")
    ap.add_argument("--pause", type=float, default=0, help="seconds between runs (per-minute token limits)")
    a = ap.parse_args()
    asyncio.run(main(a.provider, a.runs, a.patients, a.out, a.scenario, a.pause))
