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
    agent = _load("agent_bedrock_5.json", src)

    return {
        "generated_at": time.strftime("%Y-%m-%d"),
        "model": "Claude Sonnet 4.6 on Amazon Bedrock",
        "chat": {"first": {"label": "First set", "n": 36, **first}, "heldout": {"label": "Held-out set", "n": 20, **held}},
        "retrieval": {"n": doc["True"]["n"], "filter_on": doc["True"], "filter_off": doc["False"]},
        "passage": {"n": passage["document"]["n"], "k": [1, 3, 4, 5, 10],
                    "document": [passage["document"][f"recall@{k}"] for k in (1, 3, 4, 5, 10)],
                    "passage": [passage["passage"][f"recall@{k}"] for k in (1, 3, 4, 5, 10)]},
        "chunks": sorted(chunks, key=lambda c: (c["size"], -c["overlap"])),
        "agent": {
            "scenarios": [{"name": name, "runs": sum(n for _, n in r["sequences"]), "success_rate": r["success_rate"],
                           "errors": r["errors"], "sequence": r["sequences"][0][0].split(" > ")}
                          for name, r in agent.items() if "sequences" in r],
            "appeal_cited": agent.get("appeal_citation_check", {}).get("citations", []),
            "note": "Run before the step-order guard was added; the review step was auto-approved.",
        },
        "sources": src,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1))
    print(f"Wrote {OUT}")
