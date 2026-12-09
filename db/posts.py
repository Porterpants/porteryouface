from models import ChatMessage, HouseholdMember
from services.repository import Repository



def add_post(db_session, user, text):
    del db_session
    membership = HouseholdMember.query.filter_by(user_id=user['id']).first()
    if not membership:
        return None
    message, _ = Repository().create_chat_message(membership.household_id, user['id'], text)
    return message



def get_posts(db_session, user):
    del db_session
    membership = HouseholdMember.query.filter_by(user_id=user['id']).first()
    if not membership:
        return []

    messages = (
        ChatMessage.query.filter_by(household_id=membership.household_id, user_id=user['id'])
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [
        {
            'user': user['username'],
            'text': msg.body,
            'time': msg.created_at.timestamp(),
        }
        for msg in messages
    ]
