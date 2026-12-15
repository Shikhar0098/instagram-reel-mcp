FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY reel-breakdown/package*.json ./
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npm ci --no-audit --no-fund
COPY reel-breakdown/ ./
RUN chmod -R a+rX . && npm run build && npm prune --offline --omit=dev --no-audit --no-fund

FROM python:3.12-slim
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get update -o APT::Update::Error-Mode=any && apt-get upgrade -y && apt-get install -y --no-install-recommends ffmpeg tini && \
    rm -rf /var/lib/apt/lists/* && useradd -u 1000 -m app && install -d -o app -g app -m 700 /home/app/models
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    pip install --no-cache-dir pip==26.3.1 uv==0.13.9 && uv sync --system-certs --locked --no-dev --extra transcribe --no-editable --no-cache && pip uninstall -y uv pip
COPY --from=ui /usr/local/bin/node /usr/local/bin/node
COPY --from=ui /ui /app/ui
ENV PATH="/app/.venv/bin:$PATH" REEL_HOST=0.0.0.0 REEL_PORT=7860 REEL_DATA_DIR=/home/app/media \
    HF_HOME=/home/app/models REEL_WHISPER_MODEL=base REEL_WHISPER_DEVICE=cpu REEL_WHISPER_COMPUTE_TYPE=int8 \
    HF_HUB_DISABLE_XET=1 REEL_HOSTED=1 REEL_WITH_UI=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
USER app
EXPOSE 7860
HEALTHCHECK --start-period=180s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/healthz', timeout=3)"
ENTRYPOINT ["tini","-g","--"]
CMD ["python","-m","reel_mcp","serve"]
