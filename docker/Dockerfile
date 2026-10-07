FROM python:3.12-slim
LABEL org.opencontainers.image.title="Media Wall" \
      org.opencontainers.image.version="0.1.0"

WORKDIR /app
COPY requirements-service.txt /app/
RUN pip install --no-cache-dir -r requirements-service.txt
COPY service /app/service

VOLUME ["/data"]
ENTRYPOINT ["python", "-m", "service.app"]
CMD ["--config", "/config/display-service.yaml"]
