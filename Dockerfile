FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-vie && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace/EKE-Server
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/workspace/EKE-Server/.venv/bin:$PATH"
COPY EKE-Server/pyproject.toml EKE-Server/uv.lock EKE-Server/README.md ./
COPY EKE-Server/src ./src
COPY EKE-Skd/pyproject.toml EKE-Skd/README.md /workspace/EKE-Skd/
COPY EKE-Skd/src /workspace/EKE-Skd/src
COPY EKE-Core/pyproject.toml EKE-Core/README.md /workspace/EKE-Core/
COPY EKE-Core/src /workspace/EKE-Core/src
COPY EKE-Lib-local/LICENSE EKE-Lib-local/pyproject.toml EKE-Lib-local/README.md /workspace/EKE-Lib-local/
COPY EKE-Lib-local/src /workspace/EKE-Lib-local/src
ARG MINERU_GPU=0
RUN --mount=type=cache,target=/root/.cache/uv if [ "$MINERU_GPU" = 1 ]; then \
        uv sync --locked --no-dev --extra gpu; \
    else uv sync --locked --no-dev; fi
CMD ["uvicorn", "eke_ops.main:app"]
