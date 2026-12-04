FROM python:3.11-slim

WORKDIR /app

COPY services/payment-service/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=1000 --retries 5 -r requirements.txt

COPY shared/ ./shared/
COPY services/payment-service/src/ ./src/

EXPOSE 8007

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8007"]
