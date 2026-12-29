FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/dsh \
    DSH_HOME=/dsh-home

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git gh openssh-client ca-certificates nodejs npm \
    && npm install --global --no-audit --no-fund pnpm@9.15.9 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system dsh \
    && useradd --system --gid dsh --home-dir /home/dsh --create-home dsh \
    && mkdir -p /workspaces /dsh-home \
    && chown -R dsh:dsh /workspaces /dsh-home /home/dsh

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=dsh:dsh . .

USER dsh

ENTRYPOINT ["python", "-m", "dsh_worker.entrypoint"]
CMD ["celery", "-A", "dsh_worker.celery", "worker", "--loglevel=INFO", "--queues=dsh", "--concurrency=1", "--prefetch-multiplier=1"]
