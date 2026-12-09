# Roommate Hub Database Guide

Roommate Hub now defaults to a local PostgreSQL database for development. The
app does not need SSH or school server access to run on your computer.

## Local Development

1. Copy `.env.example` to `.env`.
2. Start local PostgreSQL:

```bash
docker compose up -d db
```

3. Run migrations:

```bash
flask --app youface:app db upgrade
```

4. Start Flask:

```bash
flask --app youface:app run --host 127.0.0.1 --port 5005
```

## Required Local Environment

Use local `DB_*` values:

```env
FLASK_APP=youface:app
FLASK_ENV=development
SECRET_KEY=replace-this-with-a-random-local-secret
DATABASE_URL=
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=roommatehub
DB_USER=roommatehub_app
DB_PASSWORD=local-dev-password
```

Or set one `DATABASE_URL` value directly. If set, `DATABASE_URL` takes priority
over the component values.

## Future Mini-PC Or Production Database

Use the same app config with a different `DATABASE_URL`. No route, model,
template, or repository code should change when the database moves:

```env
APP_ENV=production
FLASK_DEBUG=0
DATABASE_URL=postgresql+psycopg://roommatehub_app:change-this@192.168.1.50:5432/roommatehub
SECRET_KEY=use-a-real-random-secret
```

Replace `192.168.1.50` with the LAN IP or hostname of the future mini PC.

Do not commit real passwords or production secrets.

## Optional Remote Access

If a future database is only reachable through SSH, keep that configuration in
your own `.env` file and use `scripts/db_tunnel.sh`. Local development does not
depend on that script.

Required optional tunnel variables:

```env
SSH_JUMP_HOST=your-jump-host
SSH_TARGET_HOST=your-database-host
SSH_USERNAME=your-ssh-user
SSH_LOCAL_PORT=15432
SSH_REMOTE_DB_HOST=127.0.0.1
SSH_REMOTE_DB_PORT=5432
```

When using a tunnel, point `DATABASE_URL` at the forwarded local port.
