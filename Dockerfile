FROM python:3.11-slim
WORKDIR /app
COPY src/ ./src/
EXPOSE 6379
CMD ["python", "-u", "-m", "src.server", "--port", "6379", "--threads", "16"]
