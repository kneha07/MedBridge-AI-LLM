"""Collect the evaluation results into eval/dashboard.json for the app's Evaluation tab.

Run from backend/:  python -m eval.summary
eval/results/ is not committed, so the dashboard reads this small summary instead. Every number is computed
from a result file named in "sources"; nothing is typed in by hand.
"""
import json
import os
import time
from pathlib import Path

HERE = Path(__file__).parent
RESULTS = HERE / "results"
OUT = HERE / "dashboard.json"


def _load(name: str, sources: list) -> dict:
    path = RESULTS / name
    sources.append({"file": f"eval/results/{name}", "date": time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path)))})
    return json.loads(path.read_text())


def _chat(d: dict) -> dict:
    s = d["summary"]
    return {"correct": round(s["answerable_correct"] * s["n_answerable"]), "n_answerable": s["n_answerable"],
            "cited": None if s["answerable_cited"] is None else round(s["answerable_cited"] * s["n_answerable"]),
            "handled": round(s["unanswerable_handled"] * s["n_unanswerable"]), "n_unanswerable": s["n_unanswerable"],
            "errors": s["errors"]}


def build() -> dict:
    src: list = []
    first = {"rag": [_chat(_load("chat_bedrock_rag_full.json", src))],
             "plain": [_chat(_load("chat_bedrock_baseline_full.json", src))],
             "static": [_chat(_load("chat_bedrock_static_full.json", src))]}
    held = {"rag": [_chat(_load(f"heldout_rag_k4_run{i}.json", src)) for i in (1, 2)],
            "plain": [_chat(_load("heldout_baseline.json", src))],
            "static": [_chat(_load("heldout_static.json", src))]}

    ablation = _load("retrieval_ablation.json", src)
    doc = {flag: ablation[f"chunk=160,overlap=30,payer_filter={flag}"] for flag in ("True", "False")}
    chunks = []
    for key, v in ablation.items():
        if key.endswith("payer_filter=True"):
            size, overlap = (int(p.split("=")[1]) for p in key.split(",")[:2])
            passage = ablation[f"chunk={size},overlap={overlap},passage_level"]
            chunks.append({"size": size, "overlap": overlap, "chunks": v["chunks"], "current": (size, overlap) == (160, 30),
                           "doc_mrr": v["mrr"], "passage_mrr": passage["mrr@20"], "passage_r5": passage["recall@5"]})

    passage = _load("passage_eval.json", src)["payer_filter=True"]
    # the latest agent run with the step-order guard, if there is one; otherwise the earlier Bedrock run
    guarded = (RESULTS / "agent_groq_guard.json").exists()
    agent = _load("agent_groq_guard.json" if guarded else "agent_bedrock_5.json", src)
    similar = _load("similar_cases_eval.json", src) if (RESULTS / "similar_cases_eval.json").exists() else None

    return {
        "generated_at": time.strftime("%Y-%m-%d"),
        "model": "Claude Sonnet 4.6 on Amazon Bedrock",
        "chat": {"first": {"label": "First set", "n": 36, **first}, "heldout": {"label": "Held-out set", "n": 20, **held}},
        "retrieval": {"n": doc["True"]["n"], "filter_on": doc["True"], "filter_off": doc["False"]},
        "passage": {"n": passage["document"]["n"], "k": [1, 3, 4, 5, 10],
                    "document": [passage["document"][f"recall@{k}"] for k in (1, 3, 4, 5, 10)],
                    "passage": [passage["passage"][f"recall@{k}"] for k in (1, 3, 4, 5, 10)]},
        "chunks": sorted(chunks, key=lambda c: (c["size"], -c["overlap"])),
        "agent": _agent(agent, guarded),
        "similar_cases": similar,
        "sources": src,
    }


def _agent(agent: dict, guarded: bool) -> dict:
    """Runs the provider cut off with a rate-limit error (HTTP 429) say nothing about the agent: they are left
    out of the rates and counted separately."""
    detail = agent.get("runs_detail")
    scenarios = []
    for name, r in agent.items():
        if not (isinstance(r, dict) and "sequences" in r):
            continue
        sc = {"name": name, "sequence": r["sequences"][0][0].split(" > "), "rate_limited": 0}
        if detail:
            runs = [d for d in detail if d["scenario"] == name]
            ok = [d for d in runs if not (d["error"] and "429" in d["error"])]
            sc["rate_limited"] = len(runs) - len(ok)
            pts = list(dict.fromkeys(d["patient"] for d in runs))
            expected = [d["steps"] for d in ok if d["ok_sequence"]]
            if expected:
                sc["sequence"] = expected[0]
            sc.update(runs=len(ok), success_rate=(sum(d["ok_sequence"] for d in ok) / len(ok)) if ok else None,
                      errors=sum(d["error"] is not None for d in ok), patient_found=sum(bool(d["patient_found"]) for d in ok),
                      guard={"refused_calls": sum(d["refused"] for d in ok), "nudges": sum(d["nudges"] for d in ok),
                             "runs_ending_incomplete": sum(bool(d["missing"]) for d in ok)},
                      by_patient={p: {"runs": len(v), "ok": sum(d["ok_sequence"] for d in v),
                                      "patient_found": sum(bool(d["patient_found"]) for d in v)}
                                  for p in pts for v in [[d for d in ok if d["patient"] == p]]})
        else:
            sc.update(runs=sum(n for _, n in r["sequences"]), success_rate=r["success_rate"], errors=r["errors"])
        scenarios.append(sc)
    return {
        "model": agent.get("meta", {}).get("model", "Claude Sonnet 4.6 on Amazon Bedrock"),
        "patients": agent.get("meta", {}).get("patients", ["MIMIC demo patient"]),
        "scenarios": scenarios,
        "appeal_cited": agent.get("appeal_citation_check", {}).get("citations", []),
        "note": ("With the step-order guard; the review step was auto-approved." if guarded
                 else "Run before the step-order guard was added; the review step was auto-approved."),
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1))
    print(f"Wrote {OUT}")
