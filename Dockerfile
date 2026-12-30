FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KG_DB_PATH=/app/storage/knowledge.db KG_ENABLE_GROQ=0 KG_ENABLE_NEO4J=0
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --system --uid 10001 --create-home kg && mkdir -p /app/storage && chown kg:kg /app/storage
COPY --chown=kg:kg . .
USER kg
VOLUME ["/app/storage"]
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
