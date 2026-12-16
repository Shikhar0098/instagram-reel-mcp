FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS ui
WORKDIR /ui
COPY reel-breakdown/package*.json ./
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npm ci --no-audit --no-fund
COPY reel-breakdown/ ./
RUN chmod -R a+rX . && npm run build && npm prune --offline --omit=dev --no-audit --no-fund

# Build only local media tools. Avoid Debian's desktop, XML, RIST and TLS inputs.
FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS media
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get update -o APT::Update::Error-Mode=any && apt-get install -y --no-install-recommends \
    build-essential nasm pkg-config xz-utils libdav1d-dev zlib1g-dev
WORKDIR /build
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    python -c "import urllib.request; urllib.request.urlretrieve('https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz', 'ffmpeg.tar.xz')" && \
    echo '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433  ffmpeg.tar.xz' | sha256sum -c - && \
    tar -xf ffmpeg.tar.xz --strip-components=1
RUN ./configure --prefix=/opt/media --disable-autodetect --disable-network --disable-doc \
    --disable-static --enable-shared --disable-debug --disable-everything --disable-avdevice \
    --enable-zlib --enable-libdav1d --enable-protocol=file,pipe,fd \
    --enable-demuxer=mov,matroska,wav,aac,mp3,mpegts,ogg,flac \
    --enable-muxer=image2,rawvideo,wav,null,mp4,mov,matroska,webm,ipod,adts,ogg,mp3 \
    --enable-parser=h264,hevc,av1,vp8,vp9,mpeg4video,mpegaudio,aac,aac_latm,opus,vorbis,flac,ac3 \
    --enable-decoder=h264,hevc,libdav1d,vp8,vp9,mpeg4,mpeg2video,h263,mjpeg,prores,png,rawvideo \
    --enable-decoder=aac,aac_latm,mp3,mp3float,mp2,opus,vorbis,alac,flac,ac3,eac3,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_s16be \
    --enable-encoder=mjpeg,rawvideo,pcm_s16le,wrapped_avframe,aac \
    --enable-bsf=aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,extract_extradata,vp9_superframe \
    --enable-filter=scale,fps,format,aresample,aformat,transpose,hflip,vflip,rotate,silencedetect,volumedetect \
    && make -j4 && make install && cp COPYING.LGPLv2.1 /opt/media/ && \
    rm -rf /opt/media/include /opt/media/lib/pkgconfig /opt/media/share

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get update -o APT::Update::Error-Mode=any && apt-get upgrade -y && apt-get install -y --no-install-recommends libdav1d7 tini && \
    rm -rf /var/lib/apt/lists/* && useradd -u 1000 -m app && install -d -o app -g app -m 700 /home/app/models
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt \
    pip install --no-cache-dir pip==26.3.1 uv==0.13.9 && uv sync --system-certs --locked --no-dev --extra transcribe --extra jobs --no-editable --no-cache && pip uninstall -y uv pip
RUN --mount=from=media,source=/opt/media,target=/mnt/media \
    --mount=from=ui,source=/usr/local/bin,target=/mnt/bin \
    --mount=from=ui,source=/ui,target=/mnt/ui \
    cp -a /mnt/media /opt/media && cp /mnt/bin/node /usr/local/bin/ && cp -a /mnt/ui /app/ui && \
    echo /opt/media/lib > /etc/ld.so.conf.d/media.conf && ldconfig && \
    /opt/media/bin/ffmpeg -version && /opt/media/bin/ffprobe -version && node --version
ENV PATH="/app/.venv/bin:/opt/media/bin:$PATH" REEL_HOST=0.0.0.0 REEL_PORT=7860 REEL_DATA_DIR=/home/app/media \
    HF_HOME=/home/app/models REEL_WHISPER_MODEL=base REEL_WHISPER_DEVICE=cpu REEL_WHISPER_COMPUTE_TYPE=int8 \
    HF_HUB_DISABLE_XET=1 REEL_HOSTED=1 REEL_WITH_UI=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
USER app
EXPOSE 7860
HEALTHCHECK --interval=15s --start-period=25s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/healthz', timeout=3)"
ENTRYPOINT ["tini","-g","--"]
CMD ["python","-m","reel_mcp","serve"]
