FROM python:3.10-slim
WORKDIR /app
COPY common/requirements.txt common/requirements.txt
COPY ticket-service/requirements.txt .
RUN pip install --no-cache-dir -r common/requirements.txt -r requirements.txt
COPY common/auth.py common/auth.py
COPY ticket-service/main.py .
EXPOSE 8070
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8070"]
