FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-vie && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace/EKE-Server
ENV UV_LINK_MODE=copy PATH="/workspace/EKE-Server/.venv/bin:$PATH"
COPY EKE-Server/pyproject.toml EKE-Server/uv.lock EKE-Server/README.md ./
COPY EKE-Server/src ./src
COPY EKE-Skd/pyproject.toml EKE-Skd/README.md /workspace/EKE-Skd/
COPY EKE-Skd/src /workspace/EKE-Skd/src
COPY EKE-Core/pyproject.toml EKE-Core/README.md /workspace/EKE-Core/
COPY EKE-Core/src /workspace/EKE-Core/src
COPY EKE-Lib-local/LICENSE EKE-Lib-local/pyproject.toml EKE-Lib-local/README.md /workspace/EKE-Lib-local/
COPY EKE-Lib-local/src /workspace/EKE-Lib-local/src
ARG MINERU_GPU=0
ARG OCR_ENABLE_PADDLE=0
ARG EMBEDDINGS=0
RUN --mount=type=cache,target=/root/.cache/uv \
    set -- --locked --no-dev; \
    if [ "$MINERU_GPU" = 1 ]; then set -- "$@" --extra gpu; fi; \
    if [ "$OCR_ENABLE_PADDLE" = 1 ]; then set -- "$@" --extra paddle; fi; \
    if [ "$EMBEDDINGS" = 1 ]; then set -- "$@" --extra embeddings; fi; \
    uv sync "$@"
CMD ["uvicorn", "eke_ops.main:app"]
