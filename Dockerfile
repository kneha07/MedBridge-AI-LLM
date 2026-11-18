# MedBridge in one container (Hugging Face Spaces, Docker SDK, port 7860).
# The frontend is built and served by FastAPI from the same origin. Public data is fetched during the build;
# see backend/deploy_data.py. Secrets (GROQ_API_KEY, MEDBRIDGE_SECRET) come from the Space settings at run time.

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# empty = call the API on the same origin as the page
ENV VITE_API_URL=""
RUN npm run build

FROM python:3.12-slim
RUN useradd -m -u 1000 user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1 MEDBRIDGE_STATIC=/app/static
WORKDIR /app
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt pymupdf huggingface_hub
COPY --chown=user backend/ /app/
COPY --from=web --chown=user /web/dist /app/static
USER user
ARG MEDBRIDGE_IMR_REPO=""
ENV MEDBRIDGE_IMR_REPO=${MEDBRIDGE_IMR_REPO}
RUN python -m rag.build_corpus && python -m rag.store && python -m mimic_loader && python -m deploy_data
EXPOSE 7860
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
