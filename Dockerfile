# Stage 1: Build Vite + React frontend
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# Stage 2: Single-service FastAPI + SQLite + built SPA runtime
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PUBLIC_DEMO_MODE=true \
    STEELSYNC_DB_PATH=/tmp/steelsync_demo.db \
    GEMINI_FAST_MODEL=gemini-3.5-flash-lite \
    GEMINI_REASONING_MODEL=gemini-3.8-flash \
    PORT=8001

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY prompts/ ./prompts/
COPY schemas/ ./schemas/
COPY data/synthetic_incidents.csv ./data/synthetic_incidents.csv
COPY data/synthetic_incidents.xlsx ./data/synthetic_incidents.xlsx
COPY data/ground_truth.json ./data/ground_truth.json
COPY data/ground_truth_proposed_v2.json ./data/ground_truth_proposed_v2.json
COPY results/ ./results/
COPY experiments/productivity/ ./experiments/productivity/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN find /app -name "*.db" -delete && find /app -name "__pycache__" -type d -exec rm -rf {} +

WORKDIR /app/backend

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8001\")}/api/health', timeout=4)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
