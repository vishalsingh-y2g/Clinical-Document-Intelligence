# Clinical Document Intelligence Hub
#
# Build:  docker build -t clinical-hub .
# Run:    docker run --rm -p 8501:8501 --env-file .env clinical-hub
#
# The API key is never baked into the image — it arrives at runtime via
# --env-file or -e. See .dockerignore, which keeps .env out of the build
# context entirely so it cannot end up in a layer by accident.

FROM python:3.12-slim

# - fonts-dejavu-core: build_testset.py renders document images with a real
#   TTF. Without it Pillow falls back to a bitmap font and the degraded scans
#   come out unreadable, which quietly makes the stress test meaningless.
# - curl: the HF datasets-server fetch in build_testset.py, and the HEALTHCHECK.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
        curl \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# Dependencies first, so a code edit does not invalidate the pip layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
COPY corpus/ ./corpus/
COPY Clinical_Synthetic_Document_Batch/ ./Clinical_Synthetic_Document_Batch/

# Run as a non-root user. testset/ and results/ are created and chowned here so
# build_testset.py and the eval harnesses can write to them whether or not a
# host volume is mounted over the top.
RUN useradd --create-home --uid 10001 clinical \
    && mkdir -p /app/testset /app/results \
    && chown -R clinical:clinical /app
USER clinical

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", \
     "--server.address=0.0.0.0", \
     "--server.port=8501", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
