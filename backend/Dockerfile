# One image for the API, the worker and migrations; docker-compose.yml picks the command.

FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so code changes do not reinstall them. Exact versions from uv.lock.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EMAIL_FOLDER=/data/mail
RUN useradd --system --uid 10001 --home-dir /app flowpilot \
    && mkdir -p /data/mail \
    && chown flowpilot /data/mail
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
USER flowpilot
EXPOSE 8000
# Trusting forwarded headers lets the login rate limit see each visitor's address instead of
# the proxy's. That is only safe because the API port is never published: every request
# comes through the web container, which overwrites X-Forwarded-For.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
