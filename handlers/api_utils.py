from functools import wraps

import flask

from services.repository import Repository


def json_ok(data=None, status=200):
    payload = {'ok': True, 'data': data or {}}
    return flask.jsonify(payload), status


def json_error(message, status=400, code='bad_request', details=None):
    payload = {'ok': False, 'error': {'code': code, 'message': message}}
    if details is not None:
        payload['error']['details'] = details
    return flask.jsonify(payload), status


def get_current_user():
    user_id = flask.session.get('user_id')
    if not user_id:
        return None
    return Repository().get_user_by_id(user_id)


def require_login(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return json_error('Authentication required.', status=401, code='unauthorized')
        flask.g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def require_household(fn):
    @wraps(fn)
    @require_login
    def wrapper(*args, **kwargs):
        repo = Repository()
        membership = repo.get_membership(flask.g.current_user.id)
        if not membership:
            return json_error('User is not a member of a household.', status=403, code='household_required')
        flask.g.membership = membership
        flask.g.household_id = membership.household_id
        return fn(*args, **kwargs)

    return wrapper
