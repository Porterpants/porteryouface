# Roommate Hub: Local PostgreSQL and Future Mini-PC Plan

Roommate Hub should run independently on a developer machine first. A future
mini-PC or production database can use the same environment-variable-based
configuration without changing the Flask app code.

## 1. Local Database First

- Use PostgreSQL locally for normal development.
- Keep `DATABASE_URL` as the primary app/database contract.
- Allow `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` as a
  readable alternative for local `.env` files.
- Use Docker Compose as the simplest local PostgreSQL setup.
- Do not commit `.env`, `.env.docker`, real passwords, SSH keys, or production
  hostnames.

## 2. Flask Configuration

- Centralize environment handling in `config.py`.
- Load `.env` during local development so `flask --app youface:app ...` works
  without manually exporting every variable.
- Support `APP_ENV` or `FLASK_ENV` values for local development and future
  production/mini-PC deployment.

## 3. Migrations

- Keep Alembic migrations as the only schema authority.
- Initialize local PostgreSQL with:

```bash
flask --app youface:app db upgrade
```

- Commit model changes and migration files together.
- Tests can keep using temporary SQLite databases for speed, but migration
  changes should also be verified against local PostgreSQL.

## 4. Future Mini-PC Database

- Install PostgreSQL on the mini-PC or run it in a managed container there.
- Set a production `DATABASE_URL` that points directly at the mini-PC database.
- Do not change app code when moving database hosts; route handlers, templates,
  models, and repository code should keep using the same SQLAlchemy app config.
- Use a strong `SECRET_KEY`.
- Run `flask --app youface:app db upgrade` against that database during deploy.
- If remote network access later requires SSH, keep tunnel variables in an
  uncommitted `.env` file and keep the app itself unaware of SSH.

## 5. Verification

- `pytest -q` should pass in the local Python environment.
- `docker compose up -d db` should start the local database.
- `flask --app youface:app db upgrade` should apply migrations locally.
- `flask --app youface:app run --host 127.0.0.1 --port 5005` should start the app.
