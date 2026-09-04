FROM python:3.12-slim

WORKDIR /app

# System deps kept minimal; add build-essential only if a dependency needs compiling.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

# Runs as a non-root user for a slightly better production security posture.
RUN useradd --create-home appuser
USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
