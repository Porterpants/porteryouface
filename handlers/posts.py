import flask

from services.repository import Repository


blueprint = flask.Blueprint('posts', __name__)


@blueprint.route('/post', methods=['POST'])
def post():
    user_id = flask.session.get('user_id')
    repo = Repository()
    user = repo.get_user_by_id(user_id)
    if not user:
        flask.flash('You need to be logged in to do that.', 'danger')
        return flask.redirect(flask.url_for('login.loginscreen'))

    membership = repo.get_membership(user.id)
    if not membership:
        flask.flash('Create or join a household before posting to chat.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    post_body = (flask.request.form.get('post') or '').strip()
    if post_body:
        repo.create_chat_message(membership.household_id, user.id, post_body)
        flask.flash('Message sent.', 'success')

    return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))
