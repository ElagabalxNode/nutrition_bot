FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY main.py .
COPY assets/ ./assets/

RUN useradd --create-home --shell /bin/bash botuser \
    && mkdir -p /app/data /app/files \
    && chown -R botuser:botuser /app

USER botuser

CMD ["python", "main.py"]
