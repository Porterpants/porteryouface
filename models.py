from datetime import datetime, timezone

from extensions import db



def utcnow():
    return datetime.now(timezone.utc)


INVENTORY_LEVEL_GOOD = 'good'
INVENTORY_LEVEL_LOW = 'low'
INVENTORY_LEVEL_OUT = 'out'
INVENTORY_LEVELS = (
    INVENTORY_LEVEL_GOOD,
    INVENTORY_LEVEL_LOW,
    INVENTORY_LEVEL_OUT,
)

THEME_PREFERENCE_SYSTEM = 'system'
THEME_PREFERENCE_LIGHT = 'light'
THEME_PREFERENCE_DARK = 'dark'
THEME_PREFERENCES = (
    THEME_PREFERENCE_SYSTEM,
    THEME_PREFERENCE_LIGHT,
    THEME_PREFERENCE_DARK,
)


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=True)
    username = db.Column(db.String(50), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    theme_preference = db.Column(
        db.String(20),
        nullable=False,
        default=THEME_PREFERENCE_SYSTEM,
        server_default=THEME_PREFERENCE_SYSTEM,
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class Household(db.Model):
    __tablename__ = 'households'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class HouseholdMember(db.Model):
    __tablename__ = 'household_members'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    joined_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint('household_id', 'user_id', name='uq_household_members_household_user'),
        db.UniqueConstraint('user_id', name='uq_household_members_user_single_household'),
        db.Index('ix_household_members_household_id', 'household_id'),
    )


class HouseholdInvite(db.Model):
    __tablename__ = 'household_invites'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    code = db.Column(db.String(16), nullable=False, unique=True)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_household_invites_household_id', 'household_id'),
        db.Index('ix_household_invites_code', 'code'),
    )


class ChatMessage(db.Model):
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    reply_to_message_id = db.Column(
        db.Integer,
        db.ForeignKey('chat_messages.id', ondelete='SET NULL'),
        nullable=True,
    )
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_chat_messages_household_created_id', 'household_id', 'created_at', 'id'),
        db.Index('ix_chat_messages_reply_to_message_id', 'reply_to_message_id'),
    )


class ChatMessageReaction(db.Model):
    __tablename__ = 'chat_message_reactions'

    id = db.Column(db.Integer, primary_key=True)
    message_id = db.Column(db.Integer, db.ForeignKey('chat_messages.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    emoji = db.Column(db.String(32), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint('message_id', 'user_id', 'emoji', name='uq_chat_message_reactions_message_user_emoji'),
        db.Index('ix_chat_message_reactions_message_id', 'message_id'),
    )


class Chore(db.Model):
    __tablename__ = 'chores'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    assigned_to_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    priority = db.Column(db.String(20), nullable=False, default='medium')
    due_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='active')
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    __table_args__ = (
        db.Index('ix_chores_household_status_created', 'household_id', 'status', 'created_at'),
    )


class ChoreCompletion(db.Model):
    __tablename__ = 'chore_completions'

    id = db.Column(db.Integer, primary_key=True)
    chore_id = db.Column(db.Integer, db.ForeignKey('chores.id', ondelete='CASCADE'), nullable=False, unique=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_chore_completions_household_user_completed', 'household_id', 'user_id', 'completed_at'),
    )


class Expense(db.Model):
    __tablename__ = 'expenses'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    cost = db.Column(db.Numeric(12, 2), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_expenses_household_created', 'household_id', 'created_at'),
    )


class InventoryItem(db.Model):
    __tablename__ = 'inventory_items'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    name = db.Column(db.String(200), nullable=False)
    inventory_level = db.Column(db.String(20), nullable=False, default=INVENTORY_LEVEL_GOOD)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.Index('ix_inventory_items_household_name', 'household_id', 'name'),
    )


class GroceryContribution(db.Model):
    __tablename__ = 'grocery_contributions'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.UniqueConstraint('household_id', 'user_id', name='uq_grocery_contributions_household_user'),
        db.Index('ix_grocery_contributions_household_user', 'household_id', 'user_id'),
    )


class Event(db.Model):
    __tablename__ = 'events'

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(db.Integer, db.ForeignKey('households.id', ondelete='CASCADE'), nullable=False)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    start_time = db.Column(db.DateTime(timezone=True), nullable=False)
    end_time = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.Index('ix_events_household_start_time', 'household_id', 'start_time'),
    )


class UserFriend(db.Model):
    __tablename__ = 'user_friends'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    friend_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint('user_id', 'friend_id', name='uq_user_friends_user_friend'),
        db.Index('ix_user_friends_user_id', 'user_id'),
    )
