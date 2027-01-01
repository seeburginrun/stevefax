FROM python:3.15-slim
LABEL org.opencontainers.image.source=https://github.com/seeburginrun/stevefax
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv PATH="/app/.venv/bin:$PATH" \
    STEVEFAX_DATA=/data STEVEFAX_PORT=8750 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
COPY entrypoint.sh /entrypoint.sh
EXPOSE 8750
VOLUME /data
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s CMD ["stevefax", "healthcheck"]
ENTRYPOINT ["sh", "/entrypoint.sh"]
CMD ["stevefax"]
