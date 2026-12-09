import flask

from db import helpers, posts, users
from handlers import site_copy


blueprint = flask.Blueprint('friends', __name__)


@blueprint.route('/addfriend', methods=['POST'])
def addfriend():
    db = helpers.load_db()

    user = users.get_user_by_id(db, flask.session.get('user_id'))
    if not user:
        flask.flash('You need to be logged in to do that.', 'danger')
        return flask.redirect(flask.url_for('login.loginscreen'))

    name = flask.request.form.get('name')
    msg, category = users.add_user_friend(db, user, name)

    flask.flash(msg, category)
    return flask.redirect(flask.url_for('login.index'))


@blueprint.route('/unfriend', methods=['POST'])
def unfriend():
    db = helpers.load_db()

    user = users.get_user_by_id(db, flask.session.get('user_id'))
    if not user:
        flask.flash('You need to be logged in to do that.', 'danger')
        return flask.redirect(flask.url_for('login.loginscreen'))

    name = flask.request.form.get('name')
    msg, category = users.remove_user_friend(db, user, name)

    flask.flash(msg, category)
    return flask.redirect(flask.url_for('login.index'))


@blueprint.route('/friend/<fname>')
def view_friend(fname):
    db = helpers.load_db()

    user = users.get_user_by_id(db, flask.session.get('user_id'))
    if not user:
        flask.flash('You must be logged in to do that.', 'danger')
        return flask.redirect(flask.url_for('login.loginscreen'))

    friend = users.get_user_by_name(db, fname)
    if not friend:
        flask.flash('Friend not found.', 'danger')
        return flask.redirect(flask.url_for('login.index'))

    all_posts = posts.get_posts(db, friend)[::-1]

    return flask.render_template(
        'friend.html',
        title=site_copy.title,
        subtitle=site_copy.subtitle,
        user=user,
        username=user['username'],
        friend=friend['username'],
        friends=users.get_user_friends(db, user),
        posts=all_posts,
    )
