FROM python:3.11-slim

WORKDIR /app

COPY services/ai-service/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=1000 --retries 5 -r requirements.txt

COPY shared/ ./shared/
COPY src/config/quantaUIAddressMap.json ./config/quantaUIAddressMap.json
COPY services/ai-service/src/ ./src/

EXPOSE 8004

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8004"]
