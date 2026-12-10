# One service for hosting (for example Railway): the web app and the API together, behind one password.
# Set APP_PASSWORD (12+ characters) and mount a volume at /data. See "Hosting" in README.md.
FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV NEXT_PUBLIC_HOSTED=1 NEXT_PUBLIC_API_URL="" NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node

WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-handwriting.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-handwriting.txt \
    && pip install --no-cache-dir --no-deps rapidocr-onnxruntime
COPY backend/ai ./ai
COPY backend/app ./app

COPY --from=web /web/.next/standalone /app/web
COPY --from=web /web/.next/static /app/web/.next/static
COPY start.sh /app/start.sh

ENV INVOICEFLOW_DATA_DIR=/data NEXT_PUBLIC_HOSTED=1 NODE_ENV=production
CMD ["bash", "/app/start.sh"]
