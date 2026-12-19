FROM python:3.14-slim
WORKDIR /srv/nimbus
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && mkdir -p private_storage && chown 10001:10001 private_storage
COPY alembic.ini .
COPY alembic alembic
COPY app app
USER 10001:10001
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --no-proxy-headers"]
