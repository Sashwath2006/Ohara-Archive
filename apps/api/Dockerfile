FROM python:3.11-slim

WORKDIR /app

# Install uv
RUN pip install uv --no-cache-dir

# Copy dependency files first (layer cache)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy source
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini .

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1

EXPOSE 8080

# Start: run migrations then start the API server
CMD ["sh", "-c", "uv run alembic upgrade head && uv run uvicorn ohara.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
