FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001 /data
COPY scheduler /app/scheduler
ENV PYTHONPATH=/app BIND=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
WORKDIR /data
USER 10001
EXPOSE 8080
CMD ["python", "-m", "scheduler.api"]
