# Isolated local Linux preview/test target. The own-VM engine remains native.
FROM python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements-native.lock ./
RUN python -m pip install --no-cache-dir --require-hashes -r requirements-native.lock \
    && groupadd --system --gid 10001 media-wall \
    && useradd --system --uid 10001 --gid media-wall --home-dir /data media-wall \
    && install -d -o media-wall -g media-wall /data
COPY . ./
RUN python -c "import json; from datetime import datetime,timezone; from pathlib import Path; built_at = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z'); Path('service/build-info.json').write_text(json.dumps({'built_at': built_at}) + '\n', encoding='utf-8')"
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/api/auth/status', timeout=2).close()"
CMD ["python", "-m", "service.app", "--config", "/app/config/vm-web.example.yaml", "--data", "/data", "--preview-only", "--web-host", "0.0.0.0", "--web-port", "8080"]
