# MedBridge-AI-LLM — 4-day deployment plan

> **Scope: 4 days only, then delete everything.** This is a course / demo
> deployment, not production. It is a research prototype only — not
> HIPAA-compliant, no real patient data.

## Architecture (cheapest workable path)

| Layer | Service | Notes |
|---|---|---|
| Frontend | AWS Amplify Hosting | React 19 + Vite static build. Amplify gives HTTPS. |
| Backend | One EC2 t3.small, Docker | FastAPI + Uvicorn on port 8000. SQLite + Chroma live on the host disk. |
| LLM | Amazon Bedrock, Claude Sonnet 4.6 | `BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-6`, region `us-east-1`. This is the only LLM path the AWS credit can offset. Groq / Anthropic API / Gemini are billed outside AWS and are **not** covered by the credit. |

## Cost — 4 days, credit only

- EC2 t3.small (~$15/mo) + 20 GB gp3 EBS (~$1.60/mo): **~$2–3 for 4 days**
- Amplify frontend, light demo: **~$0–1**
- Bedrock Claude Sonnet 4.6, light demo use: **~$1–2**
- **Total for 4 days: ~$3–6**

Credit: $50 already in the AWS account, plus the $100 promotional code
`PC1IERBPOJ06W1T` (expires Sep 30, 2028), which Neha redeemed herself on
Dec 7, 2026. **Confirm the total balance and expiry on the Billing >
Credits page before deploying.**

The credit pays the AWS bill first. The card on file is only charged if
usage exceeds the credit, or for non-eligible usage. To stay within the
credit: use only the services above, keep Bedrock use light (a few
workflows, no large eval runs), and delete everything after 4 days.

## Before deploying — Neha must do these

1. **Confirm the credit balance / expiry** on Billing > Credits.
2. **Enable Bedrock model access** in the Bedrock console (us-east-1) for
   `us.anthropic.claude-sonnet-4-6`, before first use.
3. **Set an AWS Budget alarm at $10** (Billing > Budgets), alerting
   nehakumari101n@gmail.com, for the 4-day run.
4. **Generate a real `MEDBRIDGE_SECRET` at deploy time** — never commit it:
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
5. **Change / disable the public demo accounts.** The repo ships demo
   accounts (alice reviewer PIN 2468, bob staff PIN 1357) — anyone can
   also self-register a staff account. Replace them via `MEDBRIDGE_USERS`
   (e.g. `<name>:reviewer:<new-pin>,<name>:staff:<new-pin>`), or set
   `MEDBRIDGE_AUTH=off` only for a private demo.

## Deploy — EC2 backend

On an EC2 t3.small (Ubuntu, us-east-1) with an IAM role for Bedrock
attached (permission `bedrock:InvokeModel`; **no long-term AWS key in the
container — do not use `AWS_BEARER_TOKEN_BEDROCK`**), security group
allowing port 8000 only from the frontend origin / your IP:

```bash
# 1. Redeem the credit first (console), set the $10 Budget alarm, enable Bedrock model access
# 2. On EC2:
git clone https://github.com/kneha07/MedBridge-AI-LLM.git
cd MedBridge-AI-LLM/backend
pip install -r requirements.txt
python -m rag.build_corpus   # downloads 12 public policy docs; needs curl + PyMuPDF
python -m rag.store          # downloads the embedding model, builds ~191 chunks
# Without these two steps, RAG is empty (corpus/.chroma are gitignored, not in the repo).

# 3. Create backend/.env (never commit it):
#    AI_PROVIDER=bedrock
#    AWS_REGION=us-east-1
#    BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-6
#    FRONTEND_ORIGIN=https://<amplify-domain>
#    MEDBRIDGE_SECRET=<output of secrets.token_hex(32)>
#    MEDBRIDGE_USERS=<replacement accounts, see above>

# 4. Start the backend (from the repo root, using the fixed compose file in this copy):
docker compose up -d --build
#    or, without Docker: uvicorn main:app --host 0.0.0.0 --port 8000
curl http://localhost:8000/health
```

## Deploy — Amplify frontend

1. Connect the repo in Amplify Hosting.
2. Set the environment variable `VITE_API_URL=https://<ec2-host>:8000`
   (Vite inlines it at build time, so it must be set before `npm run build`).
   See `frontend/.env.production.example`.
3. Build (`npm run build`) and deploy. The Amplify URL is the frontend.
4. Set `FRONTEND_ORIGIN=https://<amplify-domain>` on the backend and
   restart it — CORS allows exactly that origin (plus localhost for dev),
   no wildcard.

## Smoke test

Open the Amplify URL, sign in, submit one workflow, check it completes,
then check the AWS bill / Credits page to confirm the credit is being
applied and spend is within the $10 budget alarm.

## Delete after 4 days — do not skip this

On day 4, or 4 days after the deploy date, whichever is the deploy start:

1. Terminate the EC2 instance (this also stops the EBS charge).
2. Delete the Amplify app.
3. Confirm in Billing that month-to-date cost has stopped growing.
4. Bedrock is pay-per-use only — stopping use stops its cost; there is
   nothing to delete there.

No domain / TLS is set up on the EC2 backend by default (the Amplify
frontend is HTTPS; the backend would be plain HTTP unless a reverse
proxy / ALB + ACM certificate is added).
