FROM python:3.10-slim
WORKDIR /app
COPY common/requirements.txt common/requirements.txt
COPY gateway/requirements.txt .
RUN pip install --no-cache-dir -r common/requirements.txt -r requirements.txt
COPY common/auth.py common/auth.py
COPY gateway/main.py gateway/resilience.py gateway/token_adapter.py ./
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
