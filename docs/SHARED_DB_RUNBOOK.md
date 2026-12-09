# Roommate Hub Database Runbook

This runbook covers the normal local PostgreSQL workflow and the later
mini-PC/production workflow. SSH tunneling is optional and not required for
local development.

## Local Startup

```bash
cp .env.example .env
docker compose up -d db
source .venv/bin/activate
flask --app youface:app db upgrade
flask --app youface:app run --host 127.0.0.1 --port 5005
```

The helper script combines dependency installation, migrations, and Flask
startup:

```bash
./scripts/dev_start.sh
```

## Migrations And Schema Ownership

Alembic migrations in `migrations/versions/` are the schema authority.

When models change:

```bash
flask --app youface:app db migrate -m "describe change"
flask --app youface:app db upgrade
```

Commit both the model changes and the generated migration file together.

## Local Verification

Check the current migration state:

```bash
flask --app youface:app db current
```

Connect to the local database:

```bash
docker compose exec db psql -U roommatehub_app -d roommatehub
```

Run the test suite:

```bash
pytest -q
```

## Backup And Export

For the local Docker database:

```bash
docker compose exec db pg_dump -U roommatehub_app roommatehub > roommatehub_backup.sql
```

For a future mini-PC database, run `pg_dump` against that database host or set
`DATABASE_URL` to that database and use its normal backup process.

## Failure Checks

- If Flask says database configuration is missing, check `.env`.
- If migrations cannot connect, make sure local PostgreSQL is running.
- If port `5432` is already in use, change `DB_PORT` in `.env` and restart Docker Compose.
- If dependencies are missing, activate the virtual environment and run `pip install -r requirements.txt`.
