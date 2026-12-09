# 公司內網版：前端從原始碼建置後放進 backend/openui/dist，後端直接連 vLLM（不啟動 LiteLLM proxy）。
# 在 repo 根目錄建置：docker build -f company/Dockerfile .
FROM node:20-bookworm-slim AS web
RUN corepack enable
WORKDIR /src/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm exec vite build

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY backend/ ./
RUN rm -rf openui/dist
COPY --from=web /src/frontend/dist openui/dist
RUN uv sync --frozen --no-dev

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
RUN useradd --create-home --uid 1000 app && mkdir -p /home/app/.openui && chown app:app /home/app/.openui
WORKDIR /app
COPY --from=builder --chown=app:app /app /app
USER app
ENV PATH="/app/.venv/bin:$PATH" OPENUI_ENVIRONMENT=local WANDB_MODE=disabled
EXPOSE 7878
ENTRYPOINT ["python", "-m", "openui"]
