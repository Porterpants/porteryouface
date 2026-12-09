from argon2.exceptions import VerifyMismatchError

from extensions import password_hasher


def hash_password(password):
    return password_hasher.hash(password)


def verify_password(password_hash, password):
    try:
        password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    return True


def authenticate_user(repo, username, password):
    user = repo.get_user_by_username(username)
    if not user:
        return None
    if not verify_password(user.password_hash, password):
        return None
    return user
