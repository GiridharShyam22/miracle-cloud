FROM python:3.14-slim
WORKDIR /srv/nimbus
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && mkdir private_storage && chown 10001:10001 private_storage
COPY app app
USER 10001:10001
ENTRYPOINT ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--no-access-log","--no-proxy-headers"]
