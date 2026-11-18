"""Data for a deployed container (run once during the Docker build, after rag.store and mimic_loader).

- Synthea synthetic patients: loaded from seed/synthea_records.json.gz (553 records, made by synthea_loader).
- Similar real reviews: the prebuilt IMR index is downloaded from a Hugging Face dataset repo
  (MEDBRIDGE_IMR_REPO, e.g. "<user>/medbridge-imr-index"), because building it takes about 15 minutes.
  Without it the app still runs; the review screen says the similar-case panel is not available.

Publish the index from a machine that has built it (python -m imr_cases --build):
    python -m deploy_data --publish-imr <user>/medbridge-imr-index
"""
import argparse
import gzip
import json
import os
import shutil
from pathlib import Path

import db
import imr_cases

HERE = Path(__file__).parent
SEED = HERE / "seed" / "synthea_records.json.gz"


def load_synthea() -> int:
    with gzip.open(SEED, "rt") as f:
        records = json.load(f)
    db.replace_synthea_records(records)
    return len(records)


def fetch_imr(repo: str) -> bool:
    from huggingface_hub import snapshot_download
    path = Path(snapshot_download(repo_id=repo, repo_type="dataset"))
    if imr_cases.DB_DIR.exists():
        shutil.rmtree(imr_cases.DB_DIR)
    shutil.copytree(path / "imr_chroma", imr_cases.DB_DIR)
    shutil.copy(path / "imr_stats.json", imr_cases.STATS)
    return True


def publish_imr(repo: str):
    from huggingface_hub import HfApi
    api = HfApi()
    api.create_repo(repo, repo_type="dataset", exist_ok=True)
    card = (HERE / "seed" / "imr_dataset_card.md").read_text()
    api.upload_file(path_or_fileobj=card.encode(), path_in_repo="README.md", repo_id=repo, repo_type="dataset")
    api.upload_folder(folder_path=str(imr_cases.DB_DIR), path_in_repo="imr_chroma", repo_id=repo, repo_type="dataset")
    api.upload_file(path_or_fileobj=str(imr_cases.STATS), path_in_repo="imr_stats.json", repo_id=repo, repo_type="dataset")
    print(f"Published https://huggingface.co/datasets/{repo}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish-imr", metavar="REPO")
    a = ap.parse_args()
    if a.publish_imr:
        publish_imr(a.publish_imr)
    else:
        print(f"Loaded {load_synthea()} Synthea patients")
        repo = os.getenv("MEDBRIDGE_IMR_REPO")
        if repo:
            fetch_imr(repo)
            print(f"Fetched the similar-review index from {repo}")
        else:
            print("MEDBRIDGE_IMR_REPO not set: the similar-review panel will be unavailable")
