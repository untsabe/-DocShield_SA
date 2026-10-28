# VeriGuard / DocShield SA: one container serving the API and the website on the same origin.
# Used by Render (render.yaml), and works on any Docker host.
#
#   docker build -t veriguard .
#   docker run -p 10000:10000 -e DOCSHIELD_SECRET=... -e DOCSHIELD_PUBLIC_HOSTS=localhost veriguard
#
# TLS is terminated by the platform (Render gives every service HTTPS). The app trusts the
# platform's X-Forwarded-Proto header and refuses anything that didn't arrive over HTTPS.

# ---------------------------------------------------------------- 1. build the website
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------- 2. API + website
FROM python:3.13-slim

# Prompt Guard 2 adds ~1GB of ML libraries and needs ~1GB more memory; off by default.
# Build with --build-arg PROMPT_GUARD=1 (and set HF_TOKEN) on a plan with 2GB+ RAM.
ARG PROMPT_GUARD=0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Tesseract reads text from photos and scanned PDFs.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-promptguard.txt ./
RUN pip install -r requirements.txt \
 && if [ "$PROMPT_GUARD" = "1" ]; then \
      pip install -r requirements-promptguard.txt --extra-index-url https://download.pytorch.org/whl/cpu; \
    fi

COPY backend/app ./app
COPY --from=web /web/dist /app/frontend/dist

# Run as an unprivileged user that can't modify the application code.
RUN useradd --system --uid 10001 --home-dir /tmp/veriguard --shell /usr/sbin/nologin veriguard
USER veriguard

ENV DOCSHIELD_ENV=production \
    DOCSHIELD_FRONTEND_DIST=/app/frontend/dist \
    DOCSHIELD_PROMPT_GUARD=${PROMPT_GUARD} \
    HF_HOME=/tmp/veriguard/hf \
    PORT=10000

EXPOSE 10000

# --proxy-headers: read the real scheme (https) from Render's proxy, which sits in front of
# every request; the container itself is not reachable from the internet.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --no-server-header --no-date-header --timeout-keep-alive 5"]
