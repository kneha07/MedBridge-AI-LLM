FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Production: no --reload. Before first start, from backend/ run:
#   python -m rag.build_corpus   # downloads 12 public policy docs; needs curl + PyMuPDF
#   python -m rag.store          # downloads the embedding model, builds ~191 chunks
# Without these, RAG is empty (corpus/.chroma are gitignored, not in the repo).
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
