# The transfers API. Build from the repository root:  docker build -f services/api/Dockerfile .
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
# Dependencies first: they change rarely, so Docker reuses this layer when only our code changed.
COPY services/api/requirements.txt .
RUN pip install -r requirements.txt
COPY shared /shared
RUN pip install --no-deps /shared
COPY services/api/app ./app

FROM base AS test
COPY services/api/requirements-dev.txt services/api/pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY db /db
COPY shared/tests ./shared_tests
COPY services/api/tests ./tests
CMD ["pytest"]

# Last stage = the default. No tests or dev tools in the image that runs, and it does not run as root.
FROM base AS runtime
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=60s --start-interval=2s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--no-server-header", "--no-access-log"]
