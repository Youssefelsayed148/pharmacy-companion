# Debian 13 ships PostgreSQL 17 client tools; a newer pg_dump can dump the older postgres:16 server.
FROM python:3.12-slim-trixie
WORKDIR /app
# pg_dump and pg_restore for the nightly backup, age for optional encrypted backups
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client age && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
