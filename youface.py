# std imports
from datetime import datetime, timezone
from pathlib import Path
import time

# installed imports
import flask
import timeago

# handlers
from handlers import (
    auth_api,
    chat_api,
    chores_api,
    events_api,
    expenses_api,
    friends,
    households_api,
    login,
    posts,
)

from config import DATABASE_CONFIG_ERROR, get_config, has_database_configured
from extensions import db, migrate, session_ext



def create_app(test_config=None):
    app = flask.Flask(__name__)
    app.config.from_object(get_config())

    if test_config:
        app.config.update(test_config)

    if not app.config.get('SQLALCHEMY_DATABASE_URI'):
        raise RuntimeError(DATABASE_CONFIG_ERROR)

    if app.config.get('SESSION_TYPE') == 'filesystem' and app.config.get('SESSION_FILE_DIR'):
        Path(app.config['SESSION_FILE_DIR']).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    session_ext.init_app(app)

    @app.template_filter('convert_time')
    def convert_time(ts):
        """A jinja template helper to convert timestamps to timeago."""
        if ts is None:
            return ''

        if isinstance(ts, (int, float)):
            event_time = datetime.fromtimestamp(ts, tz=timezone.utc)
            now = datetime.now(timezone.utc)
            return timeago.format(event_time, now)

        if isinstance(ts, datetime):
            event_time = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
            now = datetime.now(event_time.tzinfo or timezone.utc)
            return timeago.format(event_time, now)

        return timeago.format(ts, time.time())

    app.register_blueprint(friends.blueprint)
    app.register_blueprint(login.blueprint)
    app.register_blueprint(posts.blueprint)

    app.register_blueprint(auth_api.blueprint)
    app.register_blueprint(households_api.blueprint)
    app.register_blueprint(chat_api.blueprint)
    app.register_blueprint(chores_api.blueprint)
    app.register_blueprint(expenses_api.blueprint)
    app.register_blueprint(events_api.blueprint)

    return app


app = create_app() if has_database_configured() else None


if __name__ == '__main__':
    flask_app = app or create_app()
    flask_app.run(host='0.0.0.0', port=5005, debug=flask_app.config['DEBUG'], use_reloader=False, threaded=True)
