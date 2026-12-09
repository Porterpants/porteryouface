from models import HouseholdMember
from services.auth import authenticate_user, hash_password, verify_password
from services.repository import Repository


def _to_legacy_user(user):
    membership = HouseholdMember.query.filter_by(user_id=user.id).first()
    friends = [friend.username for friend in Repository().get_friends_for_user(user.id)]
    return {
        'id': user.id,
        'username': user.username,
        'password': '',
        'full_name': user.name,
        'name': user.name,
        'email': user.email or '',
        'friends': friends,
        'household_id': membership.household_id if membership else None,
        'created_at': int(user.created_at.timestamp()) if user.created_at else None,
    }

def new_user(db_session, username, password, full_name=None, email=None):
    del db_session
    repo = Repository()
    if repo.get_user_by_username(username):
        return None

    user = repo.create_user(
        name=(full_name or '').strip(),
        username=(username or '').strip(),
        password_hash=hash_password(password),
        email=(email or '').strip() or None,
    )
    return user.id

def get_user(db_session, username, password):
    del db_session
    repo = Repository()
    user = authenticate_user(repo, username, password)
    if not user:
        return None

    return _to_legacy_user(user)

def get_user_by_name(db_session, username):
    del db_session
    user = Repository().get_user_by_username(username)
    if not user:
        return None
    return _to_legacy_user(user)

def get_user_by_id(db_session, user_id):
    del db_session
    user = Repository().get_user_by_id(user_id)
    if not user:
        return None
    return _to_legacy_user(user)

def delete_user(db_session, username, password):
    del db_session
    repo = Repository()
    user = repo.get_user_by_username(username)
    if not user:
        return 0

    if not verify_password(user.password_hash, password):
        return 0

    repo.session.delete(user)
    repo.session.commit()
    return 1

def add_user_friend(db_session, user, friend):
    del db_session
    repo = Repository()
    added_friend, status = repo.add_friend(user['id'], friend)

    if status == 'missing':
        return f'User {friend} does not exist.', 'danger'
    if status == 'self':
        return 'You cannot add yourself as a friend.', 'warning'
    if status == 'exists':
        return f'You are already friends with {friend}.', 'warning'

    return f'Friend {added_friend.username} added successfully!', 'success'

def remove_user_friend(db_session, user, friend):
    del db_session
    repo = Repository()
    removed_friend, status = repo.remove_friend(user['id'], friend)

    if status == 'missing' or status == 'not_friends':
        return f'You are not friends with {friend}.', 'warning'

    return f'Friend {removed_friend.username} successfully unfriended!', 'success'

def get_user_friends(db_session, user):
    del db_session
    repo = Repository()
    friends = repo.get_friends_for_user(user['id'])
    return [_to_legacy_user(friend) for friend in friends]
