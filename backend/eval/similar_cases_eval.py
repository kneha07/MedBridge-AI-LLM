"""Are the "similar real reviews" similar, and do their outcomes carry any signal?

Run from backend/ after  python -m imr_cases --build:   python -m eval.similar_cases_eval [--n 600]

Held out by time: the queries are reviews from 2025 on, and their neighbors may only come from earlier years,
as in real use. The query is the case description only, cut before the reviewer's reasoning (eval.imr_eval's
rule), so the outcome is not in the query. Searched within the same treatment type, as the app does.

1. Relevance: share of the 5 nearest with the same treatment and the same diagnosis as the query, against
   5 random earlier reviews of the same treatment type.
2. Outcome signal: share of the 25 nearest that overruled the plan, as a score for "this review overruled the
   plan": AUC (0.5 = no signal), and the actual overrule rate in bands of that score.
"""
import argparse
import csv
import json
import random
from pathlib import Path

import imr_cases
from eval.imr_eval import query_from

OUT = Path(__file__).parent / "results" / "similar_cases_eval.json"
CUTOFF = 2025


def auc(scores: list[float], labels: list[bool]) -> float:
    """Probability that a random positive scores above a random negative (ties count half)."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def main(n: int, seed: int = 7):
    with open(imr_cases.CSV_PATH, encoding="utf-8-sig", errors="ignore") as f:
        rows = list({r["ReferenceID"]: r for r in csv.DictReader(f)}.values())
    for r in rows:
        r["group"] = imr_cases.group(r["TreatmentCategory"], r["TreatmentSubCategory"])
    past = [r for r in rows if int(r["ReportYear"] or 0) < CUTOFF]
    held = [r for r in rows if int(r["ReportYear"] or 0) >= CUTOFF and r["group"] != "Other"]
    random.seed(seed)
    queries = random.sample(held, min(n, len(held)))
    by_group = {}
    for r in past:
        by_group.setdefault(r["group"], []).append(r)

    rel = {"same_treatment": 0, "same_diagnosis": 0, "random_same_treatment": 0, "random_same_diagnosis": 0, "pairs": 0}
    scores, labels, per_group = [], [], {}
    for i, q in enumerate(queries):
        where = {"$and": [{"group": q["group"]}, {"year": {"$lt": CUTOFF}}]}
        metas, _, _ = imr_cases.neighbors(query_from(imr_cases.summary_of(q["Findings"])), where)
        top5 = metas[:5]
        rand5 = random.sample(by_group[q["group"]], min(5, len(by_group[q["group"]])))
        tsub, dsub = q["TreatmentSubCategory"] or q["TreatmentCategory"], q["DiagnosisSubCategory"] or q["DiagnosisCategory"]
        rel["same_treatment"] += sum(m["treatment"] == tsub for m in top5)
        rel["same_diagnosis"] += sum(m["diagnosis"] == dsub for m in top5)
        rel["random_same_treatment"] += sum((r["TreatmentSubCategory"] or r["TreatmentCategory"]) == tsub for r in rand5)
        rel["random_same_diagnosis"] += sum((r["DiagnosisSubCategory"] or r["DiagnosisCategory"]) == dsub for r in rand5)
        rel["pairs"] += len(top5)
        score = sum(m["outcome"] != "upheld" for m in metas) / len(metas)
        label = not q["Determination"].startswith("Upheld")
        scores.append(score)
        labels.append(label)
        per_group.setdefault(q["group"], []).append((score, label))
        if (i + 1) % 100 == 0:
            print(f"{i + 1}/{len(queries)}", flush=True)

    bands = []
    for lo, hi in ((0, 0.4), (0.4, 0.6), (0.6, 1.01)):
        inb = [y for s, y in zip(scores, labels) if lo <= s < hi]
        bands.append({"neighbors_overruled": f"{int(lo * 100)}–{min(int(hi * 100), 100)}%", "cases": len(inb),
                      "actually_overruled": round(sum(inb) / len(inb), 3) if inb else None})
    report = {
        "queries": len(queries), "held_out_from_year": CUTOFF, "neighbors": imr_cases.NEIGHBORS, "seed": seed,
        "relevance_top5": {k: round(rel[k] / rel["pairs"], 3) for k in rel if k != "pairs"},
        "outcome": {"auc": round(auc(scores, labels), 3), "base_rate_overruled": round(sum(labels) / len(labels), 3),
                    "bands": bands},
        "by_group": {g: {"queries": len(v), "auc": round(auc([s for s, _ in v], [y for _, y in v]), 3)
                         if 0 < sum(y for _, y in v) < len(v) else None}
                     for g, v in sorted(per_group.items(), key=lambda kv: -len(kv[1]))},
    }
    OUT.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    main(ap.parse_args().n)
