# NEXUS as one container: the server, the built web app, and Tesseract with
# English, Hindi, Marathi and Urdu. Railway finds this file by itself.
# Everything NEXUS stores is in /data, which has to be a volume.

FROM node:22-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY index.html vite.config.js tailwind.config.js postcss.config.js jsconfig.json ./
COPY public public
COPY src src
RUN npm run build

FROM python:3.14-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin tesseract-ocr-mar tesseract-ocr-urd \
 && rm -rf /var/lib/apt/lists/*
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 APP_ENV=production DATA_DIR=/data HOST=0.0.0.0 PORT=8001 \
    OMP_THREAD_LIMIT=1
WORKDIR /app
COPY backend/requirements.txt backend/constraints.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt -c backend/constraints.txt
COPY data data
RUN python data/generator.py
COPY backend backend
COPY --from=web /app/dist dist
WORKDIR /app/backend
EXPOSE 8001
CMD ["python", "run.py"]
