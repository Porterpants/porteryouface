import flask

from handlers.api_utils import json_error, json_ok
from handlers.session_utils import log_in_user, log_out_user
from services.auth import authenticate_user, hash_password
from services.repository import Repository


blueprint = flask.Blueprint('auth_api', __name__, url_prefix='/auth')


@blueprint.route('/signup', methods=['POST'])
def signup():
    payload = flask.request.get_json(silent=True) or {}

    name = (payload.get('name') or '').strip()
    username = (payload.get('username') or '').strip()
    password = payload.get('password') or ''
    email = (payload.get('email') or '').strip() or None

    if not name:
        return json_error('Name is required.', status=400, code='validation_error')
    if not username:
        return json_error('Username is required.', status=400, code='validation_error')
    if not password:
        return json_error('Password is required.', status=400, code='validation_error')

    repo = Repository()
    if repo.get_user_by_username(username):
        return json_error('Username already exists.', status=409, code='username_taken')

    password_hash = hash_password(password)
    user = repo.create_user(name=name, username=username, password_hash=password_hash, email=email)

    log_in_user(user)

    return json_ok(
        {
            'user': {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'username': user.username,
            }
        },
        status=201,
    )


@blueprint.route('/login', methods=['POST'])
def login():
    payload = flask.request.get_json(silent=True) or {}

    username = (payload.get('username') or '').strip()
    password = payload.get('password') or ''

    if not username or not password:
        return json_error('Username and password are required.', status=400, code='validation_error')

    repo = Repository()
    user = authenticate_user(repo, username, password)
    if not user:
        return json_error('Invalid username or password.', status=401, code='invalid_credentials')
    log_in_user(user)

    return json_ok(
        {
            'user': {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'username': user.username,
            }
        }
    )


@blueprint.route('/logout', methods=['POST'])
def logout():
    log_out_user()
    return json_ok({'message': 'Logged out.'})
