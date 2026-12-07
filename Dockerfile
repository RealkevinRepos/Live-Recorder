# Live Recorder Docker image. FFmpeg is built from a pinned upstream source archive
# in this image, instead of inheriting an unverified distro/Gyan/Homebrew binary.
FROM --platform=linux/amd64 node:20-bookworm-slim AS frontend-build
WORKDIR /frontend
COPY frontend/package.json ./package.json
RUN npm install --no-audit --no-fund --package-lock=false
COPY frontend/ ./
RUN npm run build

FROM --platform=linux/amd64 debian:bookworm-slim AS ffmpeg-build
ARG FFMPEG_VERSION=7.1.6
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates curl nasm pkg-config xz-utils yasm \
    libgnutls28-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN curl -fL "https://ffmpeg.org/releases/ffmpeg-${FFMPEG_VERSION}.tar.xz" -o ffmpeg.tar.xz \
    && mkdir source && tar -xJf ffmpeg.tar.xz -C source --strip-components=1 \
    && cd source \
    && ./configure \
       --prefix=/opt/ffmpeg \
       --disable-gpl \
       --disable-nonfree \
       --disable-autodetect \
       --disable-debug \
       --disable-doc \
       --enable-shared \
       --disable-static \
       --enable-gnutls \
       --enable-ffmpeg \
       --enable-ffprobe \
       --extra-ldflags='-Wl,-rpath,/opt/ffmpeg/lib' \
    && make -j2 \
    && make install \
    && /opt/ffmpeg/bin/ffmpeg -version | grep -F "ffmpeg version ${FFMPEG_VERSION}" \
    && /opt/ffmpeg/bin/ffmpeg -L 2>&1 | grep -i LGPL \
    && /opt/ffmpeg/bin/ffmpeg -buildconf 2>&1 | tee /tmp/ffmpeg-buildconf.txt \
    && ! grep -E -- '--enable-gpl|--enable-nonfree' /tmp/ffmpeg-buildconf.txt \
    && grep -F -- '--disable-gpl' /tmp/ffmpeg-buildconf.txt \
    && grep -F -- '--disable-nonfree' /tmp/ffmpeg-buildconf.txt \
    && mkdir -p /opt/ffmpeg/share/source /opt/ffmpeg/share/licenses \
    && cp /build/ffmpeg.tar.xz /opt/ffmpeg/share/source/ \
    && cp /build/source/COPYING.LGPLv2.1 /opt/ffmpeg/share/licenses/ \
    && { echo "FFmpeg ${FFMPEG_VERSION}"; echo "Source: https://ffmpeg.org/releases/ffmpeg-${FFMPEG_VERSION}.tar.xz"; sha256sum /build/ffmpeg.tar.xz; echo; cat /tmp/ffmpeg-buildconf.txt; } > /opt/ffmpeg/share/FFmpeg-build-info.txt

FROM --platform=linux/amd64 python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    DATA_DIR=/data \
    RECORD_DIR=/recordings \
    MAX_CONCURRENT=0 \
    MAX_RESTARTS=20 \
    LIVE_IDLE_TIMEOUT=120 \
    FFMPEG=/opt/ffmpeg/bin/ffmpeg \
    FFPROBE=/opt/ffmpeg/bin/ffprobe \
    LIVERECORDER_PORT=8088 \
    LD_LIBRARY_PATH=/opt/ffmpeg/lib
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgnutls30 tzdata \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ffmpeg-build /opt/ffmpeg /opt/ffmpeg
WORKDIR /app
COPY requirements.txt ./requirements.txt
COPY VERSION LICENSE COPYING.LESSER COPYING THIRD_PARTY_NOTICES.md ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=frontend-build /frontend/dist ./frontend/dist
RUN mkdir -p /data /recordings && /opt/ffmpeg/bin/ffprobe -version >/dev/null
EXPOSE 8088
VOLUME ["/data", "/recordings"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${LIVERECORDER_PORT:-8088}"]
