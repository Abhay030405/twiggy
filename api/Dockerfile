FROM python:3.12-slim AS packages
COPY api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r /tmp/requirements.txt
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY --from=packages /install /usr/local
COPY api/app ./app
COPY api/migrations ./migrations
COPY api/alembic.ini .
COPY scripts/mcp_smoke.py .
USER 10001:10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
