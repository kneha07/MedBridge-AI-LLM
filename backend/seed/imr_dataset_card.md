---
license: other
license_name: cc-by
license_link: https://data.chhs.ca.gov/dataset/independent-medical-review-imr-determinations-trend
pretty_name: MedBridge similar-review index (California IMR decisions)
tags:
- healthcare
- prior-authorization
---

# MedBridge similar-review index

A ChromaDB vector index (all-MiniLM-L6-v2 embeddings) of the case summaries in California's Independent Medical
Review decisions, used by the MedBridge prior-authorization demo to show the real reviews closest to a request.

**Source and attribution:** California Department of Managed Health Care, "Independent Medical Review (IMR)
Determinations, Trend", https://data.chhs.ca.gov/dataset/independent-medical-review-imr-determinations-trend
(CC BY). Derived work: case summaries cut before the "Final Result" line, duplicate rows removed, metadata
(year, treatment, diagnosis, outcome) kept. Built with `python -m imr_cases --build` in the MedBridge repository.

Past decisions are shown as context for a human reviewer, not as a prediction for any request.
