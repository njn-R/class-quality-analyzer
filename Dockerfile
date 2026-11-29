# Build the dashboard first, then serve it from the Python image.
#
# The build stage is discarded: Node never runs in production, and the runtime
# image gains only a ~250 KB static bundle. That matters because the free plan is
# 0.1 CPU / 512 MB — serving flat files is cheaper than running Streamlit's
# websocket script loop, which is where the 75-second stall came from.

FROM node:22-slim AS web

WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build


# Docker, not Render's native Python runtime: the native image has no ffmpeg, and
# a pinned base is the difference between a reproducible build and a build that
# works until a transitive dependency moves.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg is the only system dependency: ingest, keyframe sampling and audio
# downmixing all go through it.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements first so a code change does not invalidate the wheel layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=web /web/dist ./web/dist

EXPOSE 8000

# Render injects $PORT and expects the process to bind it. The exec form would
# not expand the variable, so this stays in shell form on purpose.
CMD uvicorn server.main:app --host 0.0.0.0 --port ${PORT:-8000}
