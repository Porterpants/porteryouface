import secrets
import string
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import and_, case, func, or_

from extensions import db
from models import (
    ChatMessage,
    ChatMessageReaction,
    Chore,
    ChoreCompletion,
    Event,
    Expense,
    GroceryContribution,
    Household,
    HouseholdInvite,
    HouseholdMember,
    INVENTORY_LEVELS,
    InventoryItem,
    THEME_PREFERENCES,
    User,
    UserFriend,
)

CHAT_REACTION_EMOJIS = ('👍', '❤️', '😂', '😮', '🎉')


class Repository:
    def __init__(self, session=None):
        self.session = session or db.session

    def _parse_money_amount(self, amount):
        try:
            parsed = Decimal(str(amount)).quantize(Decimal('0.01'))
        except (InvalidOperation, ValueError):
            return None

        if parsed < 0:
            return None
        return parsed

    def _normalize_inventory_level(self, level):
        normalized = (level or '').strip().lower()
        if normalized not in INVENTORY_LEVELS:
            return None
        return normalized

    def _normalize_theme_preference(self, theme_preference):
        normalized = (theme_preference or '').strip().lower()
        if normalized not in THEME_PREFERENCES:
            return None
        return normalized

    # Users/auth
    def get_user_by_username(self, username):
        if not username:
            return None
        return User.query.filter_by(username=username).first()

    def get_user_by_id(self, user_id):
        if not user_id:
            return None
        return self.session.get(User, user_id)

    def create_user(self, name, username, password_hash, email=None):
        user = User(name=name, username=username, password_hash=password_hash, email=email or None)
        self.session.add(user)
        self.session.commit()
        return user

    def update_user_theme_preference(self, user_id, theme_preference):
        normalized = self._normalize_theme_preference(theme_preference)
        if not normalized:
            return None

        user = self.get_user_by_id(user_id)
        if not user:
            return None

        user.theme_preference = normalized
        self.session.commit()
        return user

    # Legacy friend operations
    def add_friend(self, user_id, friend_username):
        friend = self.get_user_by_username(friend_username)
        if not friend:
            return None, 'missing'
        if friend.id == user_id:
            return None, 'self'

        existing = UserFriend.query.filter_by(user_id=user_id, friend_id=friend.id).first()
        if existing:
            return friend, 'exists'

        self.session.add(UserFriend(user_id=user_id, friend_id=friend.id))
        self.session.commit()
        return friend, 'ok'

    def remove_friend(self, user_id, friend_username):
        friend = self.get_user_by_username(friend_username)
        if not friend:
            return None, 'missing'

        existing = UserFriend.query.filter_by(user_id=user_id, friend_id=friend.id).first()
        if not existing:
            return friend, 'not_friends'

        self.session.delete(existing)
        self.session.commit()
        return friend, 'ok'

    def get_friends_for_user(self, user_id):
        rows = (
            self.session.query(User)
            .join(UserFriend, UserFriend.friend_id == User.id)
            .filter(UserFriend.user_id == user_id)
            .all()
        )
        return rows

    # Household
    def get_membership(self, user_id):
        return HouseholdMember.query.filter_by(user_id=user_id).first()

    def get_household_for_user(self, user_id):
        membership = self.get_membership(user_id)
        if not membership:
            return None
        return self.session.get(Household, membership.household_id)

    def _generate_invite_code(self):
        alphabet = string.ascii_uppercase + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(8))

    def create_household(self, owner_user_id, name):
        household = Household(name=name, created_by_user_id=owner_user_id)
        self.session.add(household)
        self.session.flush()

        self.session.add(HouseholdMember(household_id=household.id, user_id=owner_user_id))

        code = self._generate_unique_invite_code()
        invite = HouseholdInvite(
            household_id=household.id,
            code=code,
            created_by_user_id=owner_user_id,
            is_active=True,
        )
        self.session.add(invite)
        self.session.commit()
        return household, invite

    def _generate_unique_invite_code(self):
        for _ in range(20):
            code = self._generate_invite_code()
            if not HouseholdInvite.query.filter_by(code=code).first():
                return code
        raise RuntimeError('Unable to generate unique household code')

    def _normalize_utc_datetime(self, value):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def join_household_by_code(self, user_id, code):
        invite = HouseholdInvite.query.filter_by(code=code, is_active=True).first()
        if not invite:
            return None, 'invalid_code'

        expires_at = self._normalize_utc_datetime(invite.expires_at)
        if expires_at and expires_at <= datetime.now(timezone.utc):
            return None, 'expired'

        if self.get_membership(user_id):
            return None, 'already_in_household'

        membership = HouseholdMember(household_id=invite.household_id, user_id=user_id)
        self.session.add(membership)
        self.session.commit()
        household = self.session.get(Household, invite.household_id)
        return household, 'ok'

    def leave_household(self, user_id):
        membership = self.get_membership(user_id)
        if not membership:
            return None, 'not_in_household'

        household = self.session.get(Household, membership.household_id)
        household_name = household.name if household else None

        self.session.delete(membership)
        self.session.flush()

        remaining_members = HouseholdMember.query.filter_by(household_id=household.id).count() if household else 0
        if household and remaining_members == 0:
            self.session.delete(household)

        self.session.commit()
        return household_name, 'ok'

    def list_household_members(self, household_id):
        return (
            self.session.query(User)
            .join(HouseholdMember, HouseholdMember.user_id == User.id)
            .filter(HouseholdMember.household_id == household_id)
            .order_by(User.username.asc())
            .all()
        )

    def get_household_member_user(self, household_id, user_id):
        if not user_id:
            return None
        return (
            self.session.query(User)
            .join(HouseholdMember, HouseholdMember.user_id == User.id)
            .filter(HouseholdMember.household_id == household_id, User.id == user_id)
            .first()
        )

    def get_chat_message(self, household_id, message_id):
        if not message_id:
            return None
        return (
            ChatMessage.query
            .filter_by(id=message_id, household_id=household_id)
            .first()
        )

    # Chat
    def create_chat_message(self, household_id, user_id, body, reply_to_message_id=None):
        reply_target = None
        if reply_to_message_id is not None:
            reply_target = self.get_chat_message(household_id, reply_to_message_id)
            if not reply_target:
                return None, 'missing_reply_target'

        msg = ChatMessage(
            household_id=household_id,
            user_id=user_id,
            body=body,
            reply_to_message_id=reply_target.id if reply_target else None,
        )
        self.session.add(msg)
        self.session.commit()
        return msg, 'ok'

    def get_chat_messages(self, household_id, limit=50, before=None):
        query = ChatMessage.query.filter_by(household_id=household_id)
        if before:
            if before.isdigit():
                query = query.filter(ChatMessage.id < int(before))
            else:
                try:
                    before_dt = datetime.fromisoformat(before.replace('Z', '+00:00'))
                    query = query.filter(ChatMessage.created_at < before_dt)
                except ValueError:
                    pass

        rows = query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit).all()
        return list(reversed(rows))

    def get_chat_reactions_for_messages(self, message_ids):
        if not message_ids:
            return []
        return (
            ChatMessageReaction.query
            .filter(ChatMessageReaction.message_id.in_(message_ids))
            .order_by(
                ChatMessageReaction.message_id.asc(),
                ChatMessageReaction.emoji.asc(),
                ChatMessageReaction.created_at.asc(),
                ChatMessageReaction.id.asc(),
            )
            .all()
        )

    def toggle_chat_reaction(self, household_id, message_id, user_id, emoji):
        normalized = (emoji or '').strip()
        if normalized not in CHAT_REACTION_EMOJIS:
            return None, 'invalid_emoji'

        message = self.get_chat_message(household_id, message_id)
        if not message:
            return None, 'missing_message'

        existing = ChatMessageReaction.query.filter_by(
            message_id=message.id,
            user_id=user_id,
            emoji=normalized,
        ).first()
        if existing:
            self.session.delete(existing)
            self.session.commit()
            return message, 'removed'

        reaction = ChatMessageReaction(
            message_id=message.id,
            user_id=user_id,
            emoji=normalized,
        )
        self.session.add(reaction)
        self.session.commit()
        return message, 'added'

    # Chores
    def create_chore(
        self,
        household_id,
        created_by_user_id,
        title,
        description=None,
        assigned_to_user_id=None,
        priority='medium',
        due_date=None,
    ):
        chore = Chore(
            household_id=household_id,
            created_by_user_id=created_by_user_id,
            assigned_to_user_id=assigned_to_user_id,
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            status='active',
        )
        self.session.add(chore)
        self.session.commit()
        return chore

    def list_chores(self, household_id, status=None, assigned_to_user_id=None, unassigned_only=False):
        query = Chore.query.filter_by(household_id=household_id)
        if status:
            query = query.filter_by(status=status)
        if assigned_to_user_id is not None:
            query = query.filter_by(assigned_to_user_id=assigned_to_user_id)
        elif unassigned_only:
            query = query.filter(Chore.assigned_to_user_id.is_(None))
        return query.order_by(Chore.created_at.desc()).all()

    def get_chore(self, household_id, chore_id):
        return Chore.query.filter_by(id=chore_id, household_id=household_id).first()

    def assign_chore(self, household_id, chore_id, assigned_to_user_id):
        chore = self.get_chore(household_id, chore_id)
        if not chore:
            return None, 'missing'
        chore.assigned_to_user_id = assigned_to_user_id
        self.session.commit()
        return chore, 'ok'

    def update_chore(self, household_id, chore_id, title, description=None, priority='medium', due_date=None):
        chore = self.get_chore(household_id, chore_id)
        if not chore:
            return None, 'missing'
        chore.title = title
        chore.description = description
        chore.priority = priority
        chore.due_date = due_date
        self.session.commit()
        return chore, 'ok'

    def delete_chore(self, household_id, chore_id):
        chore = self.get_chore(household_id, chore_id)
        if not chore:
            return 'missing'
        self.session.delete(chore)
        self.session.commit()
        return 'ok'

    def complete_chore(self, household_id, chore_id, user_id):
        chore = self.get_chore(household_id, chore_id)
        if not chore:
            return None, 'missing'
        if chore.status != 'active':
            return None, 'already_completed'

        completion = ChoreCompletion(chore_id=chore.id, household_id=household_id, user_id=user_id)
        chore.status = 'completed'
        chore.completed_at = datetime.now(timezone.utc)

        self.session.add(completion)
        self.session.commit()
        return completion, 'ok'

    def chores_leaderboard(self, household_id, start=None, end=None):
        query = (
            self.session.query(
                User.id.label('user_id'),
                User.username.label('username'),
                User.name.label('name'),
                func.count(ChoreCompletion.id).label('completed_count'),
            )
            .join(ChoreCompletion, ChoreCompletion.user_id == User.id)
            .filter(ChoreCompletion.household_id == household_id)
        )

        if start:
            query = query.filter(ChoreCompletion.completed_at >= start)
        if end:
            query = query.filter(ChoreCompletion.completed_at <= end)

        rows = (
            query.group_by(User.id, User.username, User.name)
            .order_by(func.count(ChoreCompletion.id).desc(), User.username.asc())
            .all()
        )
        return rows

    # Expenses
    def create_expense(self, household_id, created_by_user_id, title, description, cost):
        amount = self._parse_money_amount(cost)
        if amount is None:
            return None

        expense = Expense(
            household_id=household_id,
            created_by_user_id=created_by_user_id,
            title=title,
            description=description,
            cost=amount,
        )
        self.session.add(expense)
        self.session.commit()
        return expense

    def list_expenses(self, household_id):
        return Expense.query.filter_by(household_id=household_id).order_by(Expense.created_at.desc()).all()

    def update_expense(self, household_id, expense_id, title, description, cost):
        expense = Expense.query.filter_by(id=expense_id, household_id=household_id).first()
        if not expense:
            return None, 'missing'

        amount = self._parse_money_amount(cost)
        if amount is None:
            return None, 'invalid_amount'

        expense.title = title
        expense.description = description
        expense.cost = amount
        self.session.commit()
        return expense, 'ok'

    def delete_expense(self, household_id, expense_id):
        expense = Expense.query.filter_by(id=expense_id, household_id=household_id).first()
        if not expense:
            return False

        self.session.delete(expense)
        self.session.commit()
        return True

    def create_inventory_item(self, household_id, created_by_user_id, name, inventory_level):
        normalized_level = self._normalize_inventory_level(inventory_level)
        if not normalized_level:
            return None

        item = InventoryItem(
            household_id=household_id,
            created_by_user_id=created_by_user_id,
            name=name,
            inventory_level=normalized_level,
        )
        self.session.add(item)
        self.session.commit()
        return item

    def list_inventory_items(self, household_id):
        urgency_order = case(
            {
                'out': 0,
                'low': 1,
                'good': 2,
            },
            value=InventoryItem.inventory_level,
            else_=3,
        )
        return (
            InventoryItem.query.filter_by(household_id=household_id)
            .order_by(urgency_order, InventoryItem.name.asc())
            .all()
        )

    def update_inventory_item(self, household_id, item_id, name, inventory_level):
        item = InventoryItem.query.filter_by(id=item_id, household_id=household_id).first()
        if not item:
            return None, 'missing'

        normalized_level = self._normalize_inventory_level(inventory_level)
        if not normalized_level:
            return None, 'invalid_level'

        item.name = name
        item.inventory_level = normalized_level
        self.session.commit()
        return item, 'ok'

    def delete_inventory_item(self, household_id, item_id):
        item = InventoryItem.query.filter_by(id=item_id, household_id=household_id).first()
        if not item:
            return False

        self.session.delete(item)
        self.session.commit()
        return True

    def get_grocery_contribution(self, household_id, user_id):
        return GroceryContribution.query.filter_by(household_id=household_id, user_id=user_id).first()

    def set_grocery_contribution(self, household_id, user_id, amount):
        parsed_amount = self._parse_money_amount(amount)
        if parsed_amount is None:
            return None, 'invalid_amount'

        contribution = self.get_grocery_contribution(household_id, user_id)
        if not contribution:
            contribution = GroceryContribution(
                household_id=household_id,
                user_id=user_id,
                amount=parsed_amount,
            )
            self.session.add(contribution)
        else:
            contribution.amount = parsed_amount

        self.session.commit()
        return contribution, 'ok'

    def list_grocery_budget_rows(self, household_id):
        return (
            self.session.query(
                User.id.label('user_id'),
                User.username.label('username'),
                User.name.label('name'),
                GroceryContribution.amount.label('amount'),
            )
            .join(HouseholdMember, HouseholdMember.user_id == User.id)
            .outerjoin(
                GroceryContribution,
                and_(
                    GroceryContribution.household_id == HouseholdMember.household_id,
                    GroceryContribution.user_id == HouseholdMember.user_id,
                ),
            )
            .filter(HouseholdMember.household_id == household_id)
            .order_by(User.username.asc())
            .all()
        )

    # Events
    def create_event(self, household_id, created_by_user_id, title, description, start_time, end_time=None):
        event = Event(
            household_id=household_id,
            created_by_user_id=created_by_user_id,
            title=title,
            description=description,
            start_time=start_time,
            end_time=end_time,
        )
        self.session.add(event)
        self.session.commit()
        return event

    def upcoming_events(self, household_id, from_dt=None):
        now = from_dt or datetime.now(timezone.utc)
        return (
            Event.query.filter(and_(Event.household_id == household_id, Event.start_time >= now))
            .order_by(Event.start_time.asc())
            .all()
        )

    def list_events(self, household_id, start=None, end=None):
        query = Event.query.filter_by(household_id=household_id)
        if start:
            query = query.filter(or_(Event.end_time.is_(None), Event.end_time >= start))
        if end:
            query = query.filter(Event.start_time <= end)
        return query.order_by(Event.start_time.asc()).all()

    def get_event(self, household_id, event_id):
        return Event.query.filter_by(id=event_id, household_id=household_id).first()

    def update_event(self, household_id, event_id, title, description, start_time, end_time=None):
        event = self.get_event(household_id, event_id)
        if not event:
            return None, 'missing'

        event.title = title
        event.description = description
        event.start_time = start_time
        event.end_time = end_time
        self.session.commit()
        return event, 'ok'

    def delete_event(self, household_id, event_id):
        event = self.get_event(household_id, event_id)
        if not event:
            return 'missing'

        self.session.delete(event)
        self.session.commit()
        return 'ok'
