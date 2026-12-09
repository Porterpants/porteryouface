from extensions import db


def load_db():
    # Maintained for compatibility with legacy handler signatures.
    return db.session
