# The back office. Build from the repository root:  docker build -f services/backoffice/Dockerfile .
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
COPY services/backoffice/requirements.txt .
RUN pip install -r requirements.txt
COPY shared /shared
RUN pip install --no-deps /shared
COPY db/queries.sql ./queries.sql
COPY services/backoffice/manage.py ./
COPY services/backoffice/backoffice ./backoffice
COPY services/backoffice/ops ./ops
# collectstatic does not use these two, but settings.py insists on having them. They are not kept in the image.
RUN DJANGO_SECRET_KEY=build DB_PASSWORD=build python manage.py collectstatic --noinput

FROM base AS test
COPY services/backoffice/requirements-dev.txt services/backoffice/pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY db /db
COPY services/backoffice/tests ./tests
CMD ["pytest"]

FROM base AS runtime
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=60s --start-interval=2s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/backoffice/health', timeout=5)"]
CMD ["gunicorn", "backoffice.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2", "--worker-tmp-dir", "/dev/shm", "--no-control-socket"]
