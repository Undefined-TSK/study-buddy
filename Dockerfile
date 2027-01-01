# syntax=docker/dockerfile:1
# 单镜像：前端在 node 阶段构建，运行时由 FastAPI 同源托管 frontend/dist。
# 依赖只从 backend/pyproject.toml 读取，不在镜像里再写一份清单。

FROM node:20-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

# 先只拷打包所需文件，让依赖层可缓存
COPY backend/pyproject.toml ./backend/pyproject.toml
COPY backend/app ./backend/app
# 可编辑安装：源码留在 /app/backend，frontend_dist 与默认 storage 才能指向正确位置
RUN pip install --no-cache-dir -e ./backend

COPY --from=frontend-build /build/dist ./frontend/dist

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /data /app
USER appuser

# 配置全部来自环境变量；compose 只覆盖值，不覆盖代码
ENV APP_ENV=prod \
    STORAGE_DIR=/data \
    DATABASE_URL=sqlite:////data/app.db \
    QDRANT_PATH=/data/qdrant \
    MODELS_DIR=/data/models \
    VECTOR_DIMENSIONS=512

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import sys,urllib.request;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4).status==200 else 1)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
