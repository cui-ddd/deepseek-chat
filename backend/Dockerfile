# ---- DeepSeek Chat 后端镜像 ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 先装依赖，充分利用镜像层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

# 生产环境用 2 个 worker；开发演示 1 个足够且省内存
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
