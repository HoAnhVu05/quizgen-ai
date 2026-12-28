FROM python:3.11-slim

WORKDIR /app

COPY services/admin-service/requirements.lock .
RUN pip install --no-cache-dir --default-timeout=1000 --retries 5 --require-hashes --only-binary :all: -r requirements.lock

COPY shared/ ./shared/
COPY services/admin-service/src/ ./src/
COPY moodle-demo/plugin/local/quizgen_bridge/ ./assets/quizgen_bridge/

RUN groupadd -r -g 10001 appgroup \
    && useradd -r -u 10001 -g appgroup -m -d /home/appuser appuser \
    && mkdir -p /app/data /home/appuser/.cache \
    && chown -R appuser:appgroup /app /home/appuser

ENV HOME=/home/appuser
USER appuser

EXPOSE 8006

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8006/health', timeout=3)" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8006", "--timeout-keep-alive", "65"]
