# Roommate Hub

Roommate Hub is a Flask web app for shared-household coordination. It gives roommates one place to manage chores, household chat, expenses, grocery contributions, events, and membership in a shared household.

The project started from a YouFace classroom codebase and has since been reshaped into a roommate-focused dashboard app. Some legacy pieces from the older project still exist, but the main product direction is household management.

## What the app does

- Create accounts and log in with password hashing via `argon2`.
- Create a household or join one with an invite code.
- View a post-login dashboard with household widgets.
- Create, assign, edit, complete, and delete chores.
- Track chore completions in a leaderboard.
- Send household chat messages and react to them.
- Record shared expenses and grocery contributions.
- Track shared inventory items.
- Create and view upcoming household events.
- Store user theme preference.

## Tech stack

- Python
- Flask
- Jinja templates
- SQLAlchemy via `Flask-SQLAlchemy`
- Alembic migrations via `Flask-Migrate`
- PostgreSQL for local development and future deployment data
- SQLite for automated tests
- Pytest
- Selenium

## Project layout

```text
.
├── handlers/              # HTML routes and JSON API blueprints
├── services/              # Repository/data access layer
├── templates/             # Server-rendered Jinja templates
├── static/                # CSS and image assets
├── migrations/            # Alembic migration environment and revisions
├── tests/                 # Pytest and Selenium coverage
├── scripts/               # Local development helper scripts
├── config.py              # Environment-based Flask configuration
├── docker-compose.yml     # Local PostgreSQL service for development
├── models.py              # SQLAlchemy models
├── extensions.py          # Flask extension setup
└── youface.py             # Flask app factory and app entry point
```

## Key routes

### Server-rendered pages

- `/` dashboard
- `/loginscreen`
- `/household/create`
- `/household/join`
- `/ui/chores`
- `/ui/expenses`
- `/ui/events`
- `/general-anonymous-vote-chatrooms`
- `/leaderboard`
- `/settings`

### JSON APIs

- `/auth/*`
- `/households/*`
- `/chat/*`
- `/chores/*`
- `/expenses/*`
- `/events/*`

## Local Development Setup

### Requirements

- Python 3.11+ recommended
- `pip`
- PostgreSQL running locally
- Docker Desktop or Docker Engine is recommended for the local database, but a normal PostgreSQL install also works

### 1. Clone the repo

```bash
git clone git@github.com:JeffCompasClassrooms/youface-s26-git-happens.git
cd youface-s26-git-happens
```

### 2. Create a virtual environment and install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell, activate the virtual environment with:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Set environment variables

Copy the example file and keep your real values in `.env`:

```bash
cp .env.example .env
```

The default example uses local PostgreSQL values that the app can combine into
a database URL:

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

If you prefer one setting, set `DATABASE_URL` directly. It takes priority over
the `DB_*` values.

### 4. Start the local database

```bash
docker compose up -d db
```

This starts PostgreSQL on `127.0.0.1:5432` using the values from `.env`.

If you install PostgreSQL directly instead of Docker, create a database and user
matching your `.env` values, then continue with the migration step.

### 5. Initialize or update the database

```bash
flask --app youface:app db upgrade
```

Alembic migrations in `migrations/versions/` create and update the local schema.

### 6. Run the app

```bash
flask --app youface:app run --host 127.0.0.1 --port 5005
```

Open `http://127.0.0.1:5005`.

You can also use the helper script:

```bash
./scripts/dev_start.sh
```

That script loads `.env`, installs dependencies, runs migrations, and starts Flask.

### Optional: running the Flask app container

The Docker image still supports `DATABASE_URL` at runtime. If PostgreSQL is
running on your computer and Flask runs in Docker, use `.env.docker.example` as
the template.

```bash
docker build -t youface-app .
cp .env.docker.example .env.docker
docker run -d -p 5005:5005 --env-file .env.docker --name youface-app youface-app
```

Do not commit `.env` or `.env.docker`.

## Database and migrations

The app uses SQLAlchemy models in [models.py](./models.py) and Alembic migrations in `migrations/versions/`.

Database location is intentionally isolated from route, model, and template
code. The app reads database settings in [config.py](./config.py), then passes
one final connection string to Flask-SQLAlchemy as `SQLALCHEMY_DATABASE_URI`.

To move from your local PC database to a LAN or mini-PC database later, change
only `.env`:

```env
APP_ENV=production
FLASK_DEBUG=0
DATABASE_URL=postgresql+psycopg://roommatehub_app:change-this@192.168.1.50:5432/roommatehub
SECRET_KEY=use-a-real-random-secret
```

Replace `192.168.1.50` with the mini PC hostname or LAN IP. After changing the
environment, run migrations against that database:

```bash
flask --app youface:app db upgrade
```

Do not change route handlers, models, templates, or repository code to move the
database. If the database host changes, update environment variables only.

Useful commands:

```bash
flask --app youface:app db upgrade
flask --app youface:app db downgrade
flask --app youface:app db current
flask --app youface:app db history
```

Why migrations matter:

- `models.py` describes the schema we want now.
- Alembic revisions describe how to move older databases to that schema safely.
- Each database keeps track of which migration revision it is currently on.

## Testing

Run the automated test suite with:

```bash
pytest -q
```

Test coverage currently includes:

- Repository/data-layer tests
- Server-rendered route tests
- JSON API tests
- Selenium browser tests

The GitHub Actions workflow runs both `pytest` and the Selenium test files on pushes and pull requests to `main`.

## Main code areas

### `handlers/login.py`

Primary server-rendered UI routes. This includes login, dashboard rendering, chores UI, expenses UI, events UI, chat page, settings, household join/create/leave flows, and leaderboard rendering.

### `handlers/*_api.py`

JSON endpoints for auth, households, chat, chores, expenses, and events.

### `services/repository.py`

Main data access layer. Most route handlers call into `Repository` rather than building queries inline.

### `templates/`

Jinja templates for the dashboard and feature pages.

### `static/youface.css`

Shared custom styling for the app.

## Data model overview

Main SQL tables/models:

- `User`
- `Household`
- `HouseholdMember`
- `HouseholdInvite`
- `ChatMessage`
- `ChatMessageReaction`
- `Chore`
- `ChoreCompletion`
- `Expense`
- `InventoryItem`
- `GroceryContribution`
- `Event`
- `UserFriend`

## Known legacy/rough edges

- The `friends` flow still uses compatibility wrappers under `db/`; those wrappers now call the SQLAlchemy repository but should eventually be folded into `services/repository.py` and normal handlers.
- Some older filenames and the repo name still reference `YouFace`, even though the current product is Roommate Hub.
- The repo contains planning docs and mockups from earlier milestones; they are useful context but not always current implementation docs.

## Recommended onboarding path

If you are new to the codebase, start here:

1. Read `youface.py` to see app creation and blueprint registration.
2. Read `models.py` to understand the core entities.
3. Read `services/repository.py` to see how data is accessed.
4. Read `handlers/login.py` for the main UI flow.
5. Run `pytest -q` before and after changes.

## Troubleshooting

### Database configuration is missing

Copy `.env.example` to `.env`, then set `DATABASE_URL` or the `DB_*` values.

### Database connection fails

Make sure PostgreSQL is running locally. If you use Docker Compose, run:

```bash
docker compose up -d db
```

Then confirm your `.env` database host, port, user, password, and database name
match the local PostgreSQL settings.

### `ModuleNotFoundError` for packages like `argon2`

Install dependencies again:

```bash
pip3 install -r requirements.txt
```

### Tests behave differently from local Postgres

Most tests run against temporary SQLite databases, so production-like Postgres behavior may still need manual verification.

## Notes for contributors

- Prefer updating the repository layer when adding or changing persistence behavior.
- Add or update tests when changing handlers, templates, or migrations.
- Be careful with migrations in any shared production or mini-PC database workflow; schema changes affect every user of that database.
