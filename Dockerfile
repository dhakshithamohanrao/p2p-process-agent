# app:  the pages and the agent, without data (CI tests it with a tiny log)
# data: downloads the log and builds the database, once
# full: both together. `docker build -t p2p .`
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS base
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM base AS data
# LightGBM needs the OpenMP library.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN uv sync --locked --no-default-groups --group agent --group warning
COPY . .
RUN uv run --no-sync python -m pipeline.build \
 && uv run --no-sync python -m early_warning.run \
 && rm -rf data/raw data/work/p2p_parquet

FROM base AS app
RUN uv sync --locked --no-default-groups --group agent --group app
COPY . .
RUN useradd --create-home p2p && mkdir -p data/work && chown -R p2p data/work
USER p2p
ENV PATH=/app/.venv/bin:$PATH P2P_HOST=0.0.0.0 PORT=8501
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import httpx; httpx.get('http://127.0.0.1:8501/_stcore/health').raise_for_status()"
CMD ["python", "serve.py"]

FROM app AS full
COPY --from=data --chown=p2p /app/data/work data/work
