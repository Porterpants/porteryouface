# Roommate Hub PostgreSQL Migration Guide

Roommate Hub uses PostgreSQL for local development and future deployment
databases. Alembic migrations in `migrations/versions/` are the only schema
authority.

## Local Setup

Start the local database:

```bash
docker compose up -d db
```

Apply migrations:

```bash
flask --app youface:app db upgrade
```

Check the current migration revision:

```bash
flask --app youface:app db current
```

## Schema Workflow

When models change:

```bash
flask --app youface:app db migrate -m "describe change"
flask --app youface:app db upgrade
```

Commit both the model changes and the generated migration file together.

## Testing

Automated tests still use temporary SQLite databases so they stay fast and do
not require a running PostgreSQL server:

```bash
pytest -q
```

Before merging database changes, also run migrations against local PostgreSQL.
