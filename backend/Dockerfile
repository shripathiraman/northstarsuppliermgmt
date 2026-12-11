# CC-14 T10: API image (also used by the one-shot migrate service).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FASTEMBED_CACHE_DIR=/app/.cache/fastembed

WORKDIR /app

RUN useradd --create-home --uid 10001 northstar

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=northstar:northstar . .
RUN mkdir -p /app/.cache/fastembed && chown -R northstar:northstar /app/.cache

USER northstar
EXPOSE 8000

# Only the web (nginx) container reaches the API on the compose network, so forwarded
# headers are trusted: request.client.host is then the real client IP for the login limit.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
