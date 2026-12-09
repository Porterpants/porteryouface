import os
from pathlib import Path
from urllib.parse import quote_plus


BASE_DIR = Path(__file__).resolve().parent
DATABASE_CONFIG_ERROR = (
    'Database configuration is missing. Set DATABASE_URL or set DB_HOST, '
    'DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD in your environment or .env file.'
)


def _strip_optional_quotes(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def load_local_env(path=None):
    """Load simple KEY=value pairs from .env without adding another dependency."""
    env_path = Path(path) if path else BASE_DIR / '.env'
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue

        key, value = line.split('=', 1)
        key = key.strip()
        if key.startswith('export '):
            key = key[len('export '):].strip()

        if not key:
            continue

        os.environ.setdefault(key, _strip_optional_quotes(value.strip()))


load_local_env()


def _database_url_from_parts():
    """Build the app DB URL from DB_* values when DATABASE_URL is not set."""
    db_name = os.getenv('DB_NAME')
    db_user = os.getenv('DB_USER')
    if not db_name or not db_user:
        return None

    db_host = os.getenv('DB_HOST', '127.0.0.1')
    db_port = os.getenv('DB_PORT', '5432')
    db_password = os.getenv('DB_PASSWORD', '')

    credentials = quote_plus(db_user)
    if db_password:
        credentials = f'{credentials}:{quote_plus(db_password)}'

    return f'postgresql+psycopg://{credentials}@{db_host}:{db_port}/{db_name}'


def get_database_url():
    """Single source of truth for the SQLAlchemy database connection string."""
    database_url = (os.getenv('DATABASE_URL') or '').strip()
    return database_url or _database_url_from_parts()


def has_database_configured():
    return get_database_url() is not None


def _env_flag(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


class BaseConfig:
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-change-me')
    SQLALCHEMY_DATABASE_URI = get_database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_TYPE = os.getenv('SESSION_TYPE', 'filesystem')
    SESSION_FILE_DIR = os.getenv('SESSION_FILE_DIR', str(BASE_DIR / 'instance' / 'flask_session'))
    SESSION_PERMANENT = False
    SEND_FILE_MAX_AGE_DEFAULT = 0


class DevelopmentConfig(BaseConfig):
    DEBUG = _env_flag('FLASK_DEBUG', True)


class ProductionConfig(BaseConfig):
    DEBUG = _env_flag('FLASK_DEBUG', False)


class TestingConfig(BaseConfig):
    TESTING = True
    SECRET_KEY = os.getenv('SECRET_KEY', 'test-secret')


CONFIG_BY_ENV = {
    'development': DevelopmentConfig,
    'dev': DevelopmentConfig,
    'local': DevelopmentConfig,
    'production': ProductionConfig,
    'prod': ProductionConfig,
    'testing': TestingConfig,
    'test': TestingConfig,
}


def get_config():
    env_name = (os.getenv('APP_ENV') or os.getenv('FLASK_ENV') or 'development').strip().lower()
    return CONFIG_BY_ENV.get(env_name, DevelopmentConfig)
