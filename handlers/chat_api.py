from collections import defaultdict

import flask

from handlers.api_utils import json_error, json_ok, require_household
from models import ChatMessage, User
from services.repository import CHAT_REACTION_EMOJIS, Repository


blueprint = flask.Blueprint('chat_api', __name__, url_prefix='/chat')


def _serialize_chat_messages(repo, household_id, current_user_id, messages):
    message_ids = [msg.id for msg in messages]
    reply_ids = {msg.reply_to_message_id for msg in messages if msg.reply_to_message_id}
    reply_rows = (
        ChatMessage.query
        .filter(ChatMessage.household_id == household_id, ChatMessage.id.in_(reply_ids))
        .all()
        if reply_ids
        else []
    )
    reply_by_id = {msg.id: msg for msg in reply_rows}

    user_ids = {msg.user_id for msg in messages}
    user_ids.update(msg.user_id for msg in reply_rows)
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    reactions = repo.get_chat_reactions_for_messages(message_ids)
    grouped_reactions = defaultdict(lambda: defaultdict(set))
    for reaction in reactions:
        grouped_reactions[reaction.message_id][reaction.emoji].add(reaction.user_id)

    serialized = []
    for msg in messages:
        reply_target = reply_by_id.get(msg.reply_to_message_id)
        reaction_summary = []
        for emoji in CHAT_REACTION_EMOJIS:
            user_ids_for_emoji = grouped_reactions[msg.id].get(emoji, set())
            if not user_ids_for_emoji:
                continue
            reaction_summary.append(
                {
                    'emoji': emoji,
                    'count': len(user_ids_for_emoji),
                    'reacted_by_current_user': current_user_id in user_ids_for_emoji,
                }
            )

        serialized.append(
            {
                'id': msg.id,
                'household_id': msg.household_id,
                'user_id': msg.user_id,
                'username': users[msg.user_id].username if msg.user_id in users else None,
                'body': msg.body,
                'timestamp': msg.created_at.isoformat(),
                'reply_to_message_id': msg.reply_to_message_id,
                'reply_to': (
                    {
                        'id': reply_target.id,
                        'user_id': reply_target.user_id,
                        'username': users[reply_target.user_id].username if reply_target.user_id in users else None,
                        'body': reply_target.body,
                    }
                    if reply_target
                    else None
                ),
                'reactions': reaction_summary,
            }
        )

    return serialized


@blueprint.route('/messages', methods=['GET'])
@require_household
def get_messages():
    limit_arg = flask.request.args.get('limit', '50')
    before = flask.request.args.get('before')

    try:
        limit = max(1, min(int(limit_arg), 100))
    except ValueError:
        return json_error('limit must be an integer.', status=400, code='validation_error')

    repo = Repository()
    messages = repo.get_chat_messages(flask.g.household_id, limit=limit, before=before)

    return json_ok(
        {
            'available_reactions': list(CHAT_REACTION_EMOJIS),
            'messages': _serialize_chat_messages(
                repo,
                flask.g.household_id,
                flask.g.current_user.id,
                messages,
            ),
        }
    )


@blueprint.route('/messages', methods=['POST'])
@require_household
def post_message():
    payload = flask.request.get_json(silent=True) or {}
    body = (payload.get('body') or '').strip()
    reply_to_message_id = payload.get('reply_to_message_id')

    if not body:
        return json_error('Message body is required.', status=400, code='validation_error')
    if len(body) > 2000:
        return json_error('Message body must be 2000 characters or fewer.', status=400, code='validation_error')
    if reply_to_message_id in ('', None):
        reply_to_message_id = None
    elif not isinstance(reply_to_message_id, int):
        return json_error('reply_to_message_id must be an integer.', status=400, code='validation_error')

    repo = Repository()
    msg, status = repo.create_chat_message(
        flask.g.household_id,
        flask.g.current_user.id,
        body,
        reply_to_message_id=reply_to_message_id,
    )
    if status == 'missing_reply_target':
        return json_error('Reply target was not found in this household.', status=404, code='not_found')

    return json_ok(
        {
            'message': _serialize_chat_messages(
                repo,
                flask.g.household_id,
                flask.g.current_user.id,
                [msg],
            )[0]
        },
        status=201,
    )


@blueprint.route('/messages/<int:message_id>/reactions', methods=['POST'])
@require_household
def toggle_reaction(message_id):
    payload = flask.request.get_json(silent=True) or {}
    emoji = payload.get('emoji')

    repo = Repository()
    message, status = repo.toggle_chat_reaction(
        flask.g.household_id,
        message_id,
        flask.g.current_user.id,
        emoji,
    )
    if status == 'invalid_emoji':
        return json_error('Unsupported reaction emoji.', status=400, code='validation_error')
    if status == 'missing_message':
        return json_error('Message not found.', status=404, code='not_found')

    return json_ok(
        {
            'status': status,
            'message': _serialize_chat_messages(
                repo,
                flask.g.household_id,
                flask.g.current_user.id,
                [message],
            )[0],
        }
    )
