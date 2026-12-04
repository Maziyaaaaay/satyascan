FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# build-essential: chromadb's native deps (e.g. hnswlib) occasionally have no
# prebuilt wheel for a given platform/Python combo and fall back to compiling
# from source. ffmpeg: extracts a frame + audio track from forwarded WhatsApp
# videos (see app/services/video_processing.py) - no Python package needed,
# invoked as a subprocess.
RUN apt-get update && apt-get install -y --no-install-recommends build-essential ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first, in their own layer, so a code-only change doesn't
# reinstall chromadb/grpc/Google SDKs on every deploy (slow on a small VM).
# A stub package lets pip resolve pyproject.toml before the code is copied.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py \
    && pip install --upgrade pip && pip install ".[real]" \
    && pip uninstall -y satyascan && rm -rf app build *.egg-info

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations

# Includes the [real] extras (Gemini/OpenAI/Vision/Translate SDKs) so the
# deployed container can use real providers as soon as API keys are set via
# environment variables - no rebuild needed to switch a service from mock to
# live. Confirmed live on Railway: without this, real provider calls fail
# with "google-generativeai is not installed."
RUN pip install --no-deps .

RUN mkdir -p /app/data

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
