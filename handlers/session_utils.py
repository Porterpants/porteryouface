import flask


def log_in_user(user):
    flask.session.clear()
    flask.session['user_id'] = user.id


def log_out_user():
    flask.session.clear()
