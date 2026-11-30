# Stage 1: install dependencies with uv into /app/.venv
# Stage 1: build the web app (React) into static files.
FROM node:24-trixie-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

# Stage 2: install the Python app.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# Stage 2: a slim runtime image with only the venv, running as a non-root user
# Stage 3: the image that runs. Only the results of stages 1 and 2 come along.
FROM python:3.12-slim-trixie
RUN useradd --create-home --uid 1000 app
COPY --from=build --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app rates /app/rates
COPY --chown=app:app alembic.ini /app/
COPY --chown=app:app migrations /app/migrations
COPY --from=web --chown=app:app /web/dist /app/web
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" KINSENAS_RATES_DIR=/app/rates KINSENAS_WEB_DIR=/app/web
USER app
EXPOSE 8000
# Bring the database schema up to date, then serve. --proxy-headers trusts X-Forwarded-For from
# Caddy so rate limits see the visitor's IP; only safe because port 8000 is never public.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn kinsenas.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
