# The wallet. Build from the repository root:  docker build -f services/wallet/Dockerfile .
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
COPY services/wallet/requirements.txt .
RUN pip install -r requirements.txt
COPY shared /shared
RUN pip install --no-deps /shared
COPY services/wallet/app ./app

FROM base AS test
COPY services/wallet/requirements-dev.txt services/wallet/pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY db /db
COPY services/wallet/tests ./tests
CMD ["pytest"]

FROM base AS runtime
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=60s --start-interval=2s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/v1/health', timeout=5)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--no-server-header", "--no-access-log"]
