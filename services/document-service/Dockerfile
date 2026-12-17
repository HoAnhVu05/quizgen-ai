FROM python:3.11-slim

WORKDIR /app

# Cài ffmpeg (nén video Q-Group) + bộ 8 ngôn ngữ Tesseract OCR 0-token nội bộ trên CPU (Việt, Anh, Trung, Nhật, Hàn, Nga, Đức, Pháp)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ffmpeg tesseract-ocr tesseract-ocr-eng tesseract-ocr-vie \
       tesseract-ocr-chi-sim tesseract-ocr-chi-tra tesseract-ocr-jpn tesseract-ocr-kor \
       tesseract-ocr-rus tesseract-ocr-deu tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*

ENV OMP_THREAD_LIMIT=1 \
    MALLOC_ARENA_MAX=2

COPY services/document-service/requirements.lock .
RUN pip install --no-cache-dir --default-timeout=1000 --retries 5 --require-hashes --only-binary :all: -r requirements.lock

COPY shared/ ./shared/
COPY services/document-service/src/ ./src/

RUN groupadd -r -g 10001 appgroup \
    && useradd -r -u 10001 -g appgroup -m -d /home/appuser appuser \
    && mkdir -p /app/data /home/appuser/.cache \
    && chown -R appuser:appgroup /app /home/appuser

ENV HOME=/home/appuser
USER appuser

EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health', timeout=3)" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8002", "--timeout-keep-alive", "65"]
