FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MINEOPS_HOME=/data

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 mineops && mkdir /data && chown mineops:mineops /data

USER mineops
WORKDIR /data
VOLUME ["/data"]
ENTRYPOINT ["mineops"]
