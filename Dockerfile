# Every base image is pinned to an exact copy, so a rebuild gives the same result.
FROM node:24-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /bin/
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
# The tools for reading documents and for tests stay out of the live server
RUN uv sync --frozen --no-default-groups --no-install-project
# Only used here, to fetch the two search models. It is not copied into the final image.
COPY scripts/download_models.py scripts/models.sha256 scripts/
RUN uv run --no-project --with huggingface-hub==2.8.0 python scripts/download_models.py --server
# The model that checks sentences adds 700 MB, and it has work only when the server writes answers
ARG LOCAL_CHECK=no
COPY scripts/shrink_model.py scripts/
RUN [ "$LOCAL_CHECK" = no ] || HF_HOME=/tmp/official uv run --no-project --with onnx==1.24.0 --with onnx-ir==1.2.0 \
    --with onnxruntime==1.32.0 --with huggingface-hub==2.8.0 python scripts/shrink_model.py && rm -rf /tmp/official
# The live server runs as another user, and the weights file is made for its maker only
RUN chmod -R a+rX models
COPY src/ src/
RUN uv sync --frozen --no-default-groups --no-editable

FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534
RUN useradd --system --uid 10001 --no-create-home stet
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY --from=build /app/models models
COPY --from=web /web/dist site
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 STET_MODELS=/app/models STET_SITE=/app/site STET_THREADS=1 ORT_DISABLE_TELEMETRY=1 PORT=8080
USER stet
EXPOSE 8080
# The server reads the visitor's address itself (src/stet/api/app.py), so uvicorn must not change it
CMD ["sh", "-c", "exec uvicorn --factory stet.api.server:start --host 0.0.0.0 --port $PORT --no-proxy-headers --no-server-header --no-access-log"]
