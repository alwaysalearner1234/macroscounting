# syntax=docker/dockerfile:1
FROM python:3.10-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

# Test stage, run from the repo root:
#   docker build --target test --build-context sampledata=./data backend
FROM base AS test
COPY requirements-dev.txt pytest.ini ./
RUN pip install -r requirements-dev.txt -c constraints.txt
COPY app ./app
COPY tests ./tests
# Tests resolve <repo>/data; inside the image the repo root is /.
COPY --from=sampledata sample_grid_match.json /data/sample_grid_match.json
RUN python -m compileall -q app tests && python -m pytest -q

# Runtime stage: no test tooling, non-root user, writable /data for SQLite.
FROM base AS runtime
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data && chown appuser:appuser /data
COPY --chown=appuser:appuser app ./app
USER appuser
EXPOSE 8000
# --proxy-headers lets FastAPI see the original https scheme behind the TLS proxy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
