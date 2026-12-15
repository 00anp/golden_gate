# Razo LLC web app
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RAZO_DATA_DIR=/data \
    HOST=0.0.0.0 \
    PORT=5001 \
    SECURE_COOKIES=true

WORKDIR /app
COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt

# Only what the web app needs. data/ holds the rules imported on first run.
COPY core ./core
COPY web ./web
COPY data/rules.json data/filter_settings.json data/settlement_settings.json ./data/

RUN useradd --system --uid 10001 --home /app razo \
    && mkdir -p /data && chown razo:razo /data
USER razo

VOLUME ["/data"]
EXPOSE 5001
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5001/login', timeout=4)"

CMD ["python", "-m", "web.app"]
