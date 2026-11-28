# Docker, not Render's native Python runtime: the native image has no ffmpeg, and
# a pinned base is the difference between a reproducible build and a build that
# works until a transitive dependency moves.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_MAXUPLOAD_MB=600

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

EXPOSE 8501

# Render injects $PORT and expects the process to bind it. The exec form would
# not expand the variable, so this stays in shell form on purpose. Falling back
# to 8501 keeps `docker run -p 8501:8501` working locally.
CMD streamlit run app.py \
      --server.port ${PORT:-8501} \
      --server.address 0.0.0.0 \
      --server.headless true
