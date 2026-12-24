FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
# The libraries (400 MB) in a layer of their own: with the code in it, every update of the code left another 400 MB on the server's disk.
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
COPY config ./config
COPY ledger ./ledger
ENV PATH="/app/.venv/bin:$PATH"
CMD ["tradebot", "run"]
