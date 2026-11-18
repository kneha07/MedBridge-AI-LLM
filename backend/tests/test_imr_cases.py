"""Similar-cases search over IMR decisions, on a tiny made-up file (the real index is not needed)."""
import csv

import pytest

import imr_cases

FIELDS = ["ReferenceID", "ReportYear", "DiagnosisCategory", "DiagnosisSubCategory", "TreatmentCategory",
          "TreatmentSubCategory", "Determination", "Type", "AgeRange", "PatientGender", "IMRType", "DaysToReview",
          "DaysToAdopt", "Findings"]
LEAD = "Findings: The physician reviewer found that Nature of Statutory Criteria/Case Summary: "
ROWS = [
    ("MN1", "Orth/Musculoskeletal", "Back Pain", "Diag Imag & Screen", "MRI", "Overturned Decision of Health Plan",
     "A patient has requested authorization and coverage for a lumbar spine MRI for low back pain and sciatica. "
     "Six weeks of physical therapy failed. Therefore, the lumbar MRI is medically necessary for this patient.",
     "The reviewer determined that the requested service is medically necessary."),
    ("MN2", "Orth/Musculoskeletal", "Back Pain", "Diag Imag & Screen", "MRI", "Upheld Decision of Health Plan",
     "A patient has requested a lumbar MRI for low back pain of two weeks. There is no documentation of "
     "conservative treatment. Therefore, the lumbar MRI is not medically necessary.",
     "The reviewer determined that the requested service is not medically necessary."),
    ("MN3", "Orth/Musculoskeletal", "Knee Problem/Pain", "Diag Imag & Screen", "MRI", "Overturned Decision of Health Plan",
     "A patient has requested a knee MRI and a lumbar MRI. Therefore, the knee MRI is medically necessary.",
     "The reviewer determined that a portion of the requested services is medically necessary."),
    ("MN4", "Cancer", "Breast", "Diag Imag & Screen", "Mammography", "Overturned Decision of Health Plan",
     "A patient has requested a screening mammogram. Therefore, the mammogram is medically necessary.",
     "The reviewer determined that the requested service is medically necessary."),
    ("MN5", "Mental", "Depression", "Pharmacy", "Antidepressant", "Upheld Decision of Health Plan",
     "A patient has requested a brand-name antidepressant. Therefore, it is not medically necessary.",
     "The reviewer determined that the requested service is not medically necessary."),
]


@pytest.fixture
def index(tmp_path, monkeypatch):
    path = tmp_path / "imr.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for rid, dc, dsc, tc, tsc, det, summary, result in ROWS:
            w.writerow({"ReferenceID": rid, "ReportYear": "2024", "DiagnosisCategory": dc, "DiagnosisSubCategory": dsc,
                        "TreatmentCategory": tc, "TreatmentSubCategory": tsc, "Determination": det,
                        "Type": "Medical Necessity", "AgeRange": "41-50", "PatientGender": "Female",
                        "Findings": LEAD + summary + "Final Result: " + result})
    monkeypatch.setattr(imr_cases, "DB_DIR", tmp_path / "chroma")
    monkeypatch.setattr(imr_cases, "STATS", tmp_path / "stats.json")
    assert imr_cases.build(path) == len(ROWS)
    return imr_cases


def test_outcomes_and_text_are_parsed():
    assert imr_cases.outcome("Upheld Decision of Health Plan", "") == "upheld"
    assert imr_cases.outcome("Overturned Decision of Health Plan", "a portion of the requested services") == "partly overturned"
    s = imr_cases.summary_of(LEAD + "A patient asked. Therefore, X is not medically necessary.Final Result: upheld")
    assert s == "A patient asked. Therefore, X is not medically necessary."
    assert imr_cases.deciding_sentence(s) == "Therefore, X is not medically necessary."


def test_similar_compares_only_the_same_treatment_type(index):
    r = index.similar("MRI", "Lumbar spine MRI for chronic low back pain after physical therapy", k=3)
    assert r["group"] == "MRI" and r["neighbors"] == 3
    assert {c["id"] for c in r["cases"]} == {"MN1", "MN2", "MN3"}
    assert r["outcomes"] == {"overturned": 1, "partly overturned": 1, "upheld": 1}
    assert r["cases"][0]["id"] in ("MN1", "MN2") and r["cases"][0]["deciding"].startswith("Therefore")
    assert r["source"]["license"] == "CC BY"


def test_unknown_treatment_type_searches_everything(index):
    r = index.similar("Something new", "screening mammogram")
    assert r["group"] == "all treatments" and r["cases"][0]["id"] == "MN4"


def test_missing_index_says_how_to_build(tmp_path, monkeypatch):
    monkeypatch.setattr(imr_cases, "STATS", tmp_path / "none.json")
    with pytest.raises(FileNotFoundError, match="--build"):
        imr_cases.similar("MRI", "x")


def test_reason_is_the_case_specific_sentence_before_the_conclusion():
    s = ("Guidelines recommend six weeks of conservative care. In this case, there is no documentation of physical "
         "therapy. Therefore, the lumbar MRI is not medically necessary.")
    assert imr_cases.reason_sentence(s) == "In this case, there is no documentation of physical therapy."
    assert imr_cases.reason_sentence("Therefore, the MRI is medically necessary.") == ""
