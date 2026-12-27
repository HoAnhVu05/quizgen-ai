FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    chromium \
    fonts-dejavu-core \
    fonts-liberation2 \
    fonts-noto-core \
    poppler-utils \
    curl \
    && rm -rf /var/lib/apt/lists/*

ENV CHROMIUM_PATH=/usr/bin/chromium

COPY services/exam-service/requirements.lock .
RUN pip install --no-cache-dir --default-timeout=1000 --retries 5 --require-hashes --only-binary :all: -r requirements.lock

COPY shared/ ./shared/
COPY services/exam-service/src/ ./src/

RUN groupadd -r -g 10001 appgroup \
    && useradd -r -u 10001 -g appgroup -m -d /home/appuser appuser \
    && mkdir -p /app/data /home/appuser/.cache \
    && chown -R appuser:appgroup /app /home/appuser

ENV HOME=/home/appuser
ENV PORT=8005
USER appuser
EXPOSE 8005

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8005/health || exit 1

CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 65"]
