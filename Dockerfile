# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv
FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
COPY --from=uv /uv /uvx /usr/local/bin/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" HOME=/tmp
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY tests/fixtures ./tests/fixtures
COPY infra/bootstrap.py ./infra/bootstrap.py
RUN uv sync --frozen --no-dev --no-editable \
    && groupadd --gid 10001 riskdesk \
    && useradd --uid 10001 --gid 10001 --no-create-home riskdesk \
    && mkdir -p /data /realm \
    && chown 10001:10001 /data /realm
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "riskdesk.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
