# pg_dump and pg_restore must match the server (postgres:16): a newer pg_dump writes settings it rejects.
FROM postgres:16-trixie AS pgclient

FROM python:3.12-slim-trixie AS base
WORKDIR /app
# libpq and compression libraries for the copied tools, age for optional encrypted backups
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 liblz4-1 libzstd1 zlib1g age && rm -rf /var/lib/apt/lists/*
COPY --from=pgclient /usr/lib/postgresql/16/bin/pg_dump /usr/lib/postgresql/16/bin/pg_restore /usr/local/bin/
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The tests use the stage above, so a code change does not reinstall anything
FROM base
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
