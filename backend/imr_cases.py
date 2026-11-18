"""Similar real cases: California DMHC Independent Medical Review (IMR) decisions.

Source: California Department of Managed Health Care, "Independent Medical Review (IMR) Determinations, Trend",
data.chhs.ca.gov, CC BY. Every IMR decision since 2001, each with the reviewer's case summary and reasoning.

Build once (about 15 minutes on a laptop CPU; download first with  python -m eval.imr_eval --download):
    python -m imr_cases --build
The index lives in data/imr_chroma (not committed). similar() finds the reviews whose case summaries are
closest to a request and reports how they were decided. Similar past cases describe what reviewers decided;
they are not a prediction for this request.
"""
import argparse
import csv
import json
import re
import sys
import threading
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
CSV_PATH = HERE / "data" / "imr.csv"
DB_DIR = HERE / "data" / "imr_chroma"
STATS = HERE / "data" / "imr_stats.json"
COLLECTION = "imr_cases"
SOURCE = {"name": "California DMHC Independent Medical Review decisions", "license": "CC BY",
          "url": "https://data.chhs.ca.gov/dataset/independent-medical-review-imr-determinations-trend"}
NEIGHBORS = 25

_SURGERY = ("Orthopedic Proc", "Gen Surg Proc", "Neurosurgery Proc", "Cardio-Vasc Proc", "Ear-Nose-Thro Proc",
            "Ob-Gyn Proc", "Urology Proc", "Ophthalmology Proc", "Reconstr/Plast Proc", "Surgery")


def group(category: str, sub: str) -> str:
    """IMR treatment category -> the request form's treatment types (so MRI requests are compared with MRI reviews)."""
    if sub == "MRI":
        return "MRI"
    if sub == "CT Scan":
        return "CT Scan"
    if sub in ("Lab Work", "Genetic/Genomic Test"):
        return "Lab Tests"
    if category == "Rehab/ Svc - Outpt":
        return "Physical Therapy"
    if category in _SURGERY:
        return "Surgery"
    if category == "Diag/ MD Eval":
        return "Specialist Referral"
    if category == "Pharmacy":
        return "Medication"
    return "Other"


def summary_of(findings: str) -> str:
    """The reviewer's case summary and reasoning, without the boilerplate lead-in or the Final Result line."""
    text = findings.split("Final Result", 1)[0]
    text = re.sub(r"^.*?Case Summary:\s*", "", text, count=1, flags=re.S)
    text = re.sub(r"^\s*Findings:\s*(?:The physician reviewer found that\s*)?", "", text)
    return re.sub(r"\s+", " ", text).strip()


def final_result(findings: str) -> str:
    m = re.search(r"Final Result:\s*(.*)$", findings, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def outcome(determination: str, result: str) -> str:
    if determination.startswith("Upheld"):
        return "upheld"
    return "partly overturned" if re.search(r"\b(?:a portion|part of|some of)\b", result, re.I) else "overturned"


def deciding_sentence(summary: str) -> str:
    """The reviewer's conclusion: the last sentence that says something is (not) medically necessary or appropriate."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", summary)
    hits = [s for s in sentences if re.search(r"\b(?:not )?(?:medically necessary|appropriate|likely to be more beneficial)", s, re.I)]
    return (hits[-1] if hits else sentences[-1]).strip()[:400]


_cached = None
_lock = threading.Lock()


REASON = re.compile(r"^(?:In this (?:case|patient)|In the present case|Here,|The (?:submitted |available )?(?:medical )?records?"
                    r"|The documentation|There (?:is|was) (?:no|a lack|insufficient)|This patient|The patient (?:has|had) "
                    r"(?:failed|tried|completed|undergone)|Given)", re.I)


def reason_sentence(summary: str) -> str:
    """Why the reviewer decided: the last case-specific sentence before the conclusion ('In this case, ...')."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", summary)
    conclusion = deciding_sentence(summary)
    hits = [x for x in sentences if REASON.search(x.strip()) and x.strip()[:400] != conclusion]
    return hits[-1].strip()[:420] if hits else ""


def _collection(create: bool = False):
    """One client and collection per process: ChromaDB's client cache is not safe to build from several threads."""
    global _cached
    if not create and _cached is not None:
        return _cached
    with _lock:
        if not create and _cached is not None:
            return _cached
        _cached = _open(create)
        return _cached


def _open(create: bool):
    import chromadb
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    from rag.store import EMBED_MODEL
    client = chromadb.PersistentClient(path=str(DB_DIR))
    ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
    if create:
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass
        return client.create_collection(COLLECTION, embedding_function=ef, metadata={"hnsw:space": "cosine"})
    return client.get_collection(COLLECTION, embedding_function=ef)


def build(csv_path: Path = CSV_PATH, batch: int = 512) -> int:
    if not csv_path.exists():
        sys.exit(f"{csv_path} not found. Download it first: python -m eval.imr_eval --download")
    with open(csv_path, encoding="utf-8-sig", errors="ignore") as f:
        rows = list({r["ReferenceID"]: r for r in csv.DictReader(f)}.values())  # the file repeats 39 rows verbatim
    col = _collection(create=True)
    stats = Counter()
    for i in range(0, len(rows), batch):
        chunk = rows[i:i + batch]
        docs, metas, ids = [], [], []
        for r in chunk:
            summary = summary_of(r["Findings"])
            if not summary:
                continue
            g, res = group(r["TreatmentCategory"], r["TreatmentSubCategory"]), final_result(r["Findings"])
            out = outcome(r["Determination"], res)
            stats[(g, out)] += 1
            docs.append(summary[:1500])
            metas.append({"id": r["ReferenceID"], "year": int(r["ReportYear"] or 0), "group": g, "outcome": out,
                          "diagnosis": r["DiagnosisSubCategory"] or r["DiagnosisCategory"],
                          "treatment": r["TreatmentSubCategory"] or r["TreatmentCategory"], "type": r["Type"],
                          "age": r["AgeRange"], "gender": r["PatientGender"], "result": res[:400]})
            ids.append(r["ReferenceID"])
        col.upsert(documents=docs, metadatas=metas, ids=ids)
        print(f"{min(i + batch, len(rows))}/{len(rows)}", flush=True)
    by_group = {}
    for (g, out), n in stats.items():
        by_group.setdefault(g, Counter())[out] += n
    STATS.write_text(json.dumps({g: dict(c) for g, c in by_group.items()}, indent=1))
    return col.count()


def neighbors(query: str, where: dict | None = None, n: int = NEIGHBORS):
    """(metadatas, documents, cosine distances) of the n closest reviews matching `where`."""
    res = _collection().query(query_texts=[query], n_results=n, where=where)
    return res["metadatas"][0], res["documents"][0], res["distances"][0]


def similar(treatment_type: str, description: str, diagnosis: str = "", k: int = 5) -> dict:
    """The NEIGHBORS closest reviews of the same treatment type, their outcomes, and the k closest in full."""
    if not STATS.exists():
        raise FileNotFoundError("The case index is not built. Run: python -m imr_cases --build")
    query = " ".join(x for x in (f"A patient has requested authorization and coverage for {treatment_type}.",
                                 description, diagnosis) if x)
    where = {"group": treatment_type} if treatment_type in json.loads(STATS.read_text()) else None
    metas, docs, dists = neighbors(query, where)
    counts = Counter(m["outcome"] for m in metas)
    base = json.loads(STATS.read_text()).get(treatment_type if where else "", {})
    return {
        "neighbors": len(metas), "group": treatment_type if where else "all treatments",
        "outcomes": {o: counts.get(o, 0) for o in ("overturned", "partly overturned", "upheld")},
        "group_outcomes": base,
        "cases": [{**m, "similarity": round(1 - d, 3), "summary": doc, "deciding": deciding_sentence(doc),
                   "reason": reason_sentence(doc)}
                  for m, doc, d in list(zip(metas, docs, dists))[:k]],
        "source": SOURCE,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--query", nargs=2, metavar=("TREATMENT_TYPE", "DESCRIPTION"))
    a = ap.parse_args()
    if a.build:
        print(f"Indexed {build()} reviews into {DB_DIR}")
    if a.query:
        print(json.dumps(similar(*a.query), indent=1)[:4000])
