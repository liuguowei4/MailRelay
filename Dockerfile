FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    DATA_DIR=/app/data
WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && mkdir -m 700 /app/data \
    && chown 10001:10001 /app/data

COPY api/ api/
COPY config/ config/
COPY engine/ engine/
COPY mailer/ mailer/
COPY storage/ storage/
COPY static/ static/
COPY main.py ./

USER 10001:10001
VOLUME ["/app/data"]
EXPOSE 8080
CMD ["python", "main.py"]
