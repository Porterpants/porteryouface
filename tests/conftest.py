from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from extensions import db
from services.repository import Repository
from youface import create_app


@pytest.fixture()
def app(tmp_path):
    db_path = tmp_path / 'test.db'
    session_dir = tmp_path / 'flask_session'
    session_dir.mkdir(parents=True, exist_ok=True)

    app = create_app(
        {
            'TESTING': True,
            'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}',
            'SESSION_FILE_DIR': str(session_dir),
            'SESSION_TYPE': 'filesystem',
            'SECRET_KEY': 'test-secret',
        }
    )

    with app.app_context():
        db.create_all()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def app_ctx(app):
    with app.app_context():
        yield app


@pytest.fixture()
def repo(app_ctx):
    return Repository()
