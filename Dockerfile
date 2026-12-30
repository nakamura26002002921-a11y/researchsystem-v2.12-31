# app イメージ。タグ固定・依存は uv.lock どおり。実行時に外部から何も取得しない。
FROM python:3.12.13-slim-bookworm
ENV UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.10.8 && uv sync --frozen --no-dev
COPY . .
RUN useradd --create-home --uid 10001 labgraph \
 && mkdir -p /app/data \
 && chown -R labgraph:labgraph /app \
 && chmod +x /app/deploy/entrypoint.sh
USER labgraph
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
