"""Deploy MedBridge to a Hugging Face Space (Docker), and update it later with the same command.

One-time setup:
    hf auth login                      # paste a token with write access (huggingface.co/settings/tokens)
    cd backend && python -m deploy_data --publish-imr <user>/medbridge-imr-index   # needs the built IMR index

Deploy or update (from the repository root):
    backend/venv/bin/python deploy/hf_space.py <user>/medbridge --imr-repo <user>/medbridge-imr-index
    backend/venv/bin/python deploy/hf_space.py <user>/medbridge --set-secrets   # also send GROQ_API_KEY from .env

The Space rebuilds on every upload; the URL stays the same. Secrets are sent only with --set-secrets.
"""
import argparse
import secrets
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
CARD = ROOT / "deploy" / "space_README.md"
IGNORE = ["**/node_modules/**", "**/__pycache__/**", "**/.DS_Store", ".git/**", ".env", "backend/venv/**",
          "backend/data/**", "backend/rag/.chroma/**", "backend/rag/corpus/**", "backend/medbridge.db*",
          "backend/eval/results/**", "frontend/dist/**", "INFO7375_template_final_project/**", "presentation/**",
          "*.pdf", "*.gif", "README.md", "deploy/**", "medbridge_demo*"]


def env_value(name: str) -> str | None:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def main(space: str, imr_repo: str | None, set_secrets: bool):
    api = HfApi()
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    if imr_repo:
        api.add_space_variable(space, "MEDBRIDGE_IMR_REPO", imr_repo)
    if set_secrets:
        key = env_value("GROQ_API_KEY")
        if not key:
            raise SystemExit("GROQ_API_KEY not found in .env")
        api.add_space_secret(space, "GROQ_API_KEY", key)
        api.add_space_variable(space, "AI_PROVIDER", "groq")
        # signs sign-in tokens; a fixed secret keeps people signed in across restarts
        api.add_space_secret(space, "MEDBRIDGE_SECRET", secrets.token_urlsafe(32))
    api.upload_file(path_or_fileobj=str(CARD), path_in_repo="README.md", repo_id=space, repo_type="space")
    api.upload_folder(folder_path=str(ROOT), repo_id=space, repo_type="space", ignore_patterns=IGNORE,
                      commit_message="Deploy MedBridge")
    user, name = space.split("/")
    print(f"Uploaded. Build log: https://huggingface.co/spaces/{space}?logs=build")
    print(f"App URL: https://{user.lower()}-{name.lower().replace('_', '-')}.hf.space")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("space", help="<user>/<space-name>")
    ap.add_argument("--imr-repo", help="dataset repo with the similar-review index")
    ap.add_argument("--set-secrets", action="store_true", help="send GROQ_API_KEY from .env to the Space")
    a = ap.parse_args()
    main(a.space, a.imr_repo, a.set_secrets)
