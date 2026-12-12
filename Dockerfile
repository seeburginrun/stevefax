FROM python:3.12-slim
LABEL org.opencontainers.image.source=https://github.com/seeburginrun/stevefax
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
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
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8750/healthz', timeout=4)"
ENTRYPOINT ["sh", "/entrypoint.sh"]
CMD ["stevefax"]
