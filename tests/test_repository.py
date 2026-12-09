from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from models import Household, HouseholdInvite, HouseholdMember, User


@pytest.fixture()
def user_factory(repo):
    created_users = []

    def create_user(username, name=None, email=None):
        user = repo.create_user(
            name=name or username.title(),
            username=username,
            password_hash=f'hash-{username}',
            email=email,
        )
        created_users.append(user)
        return user

    return create_user


def test_create_household_creates_owner_membership_and_invite(repo, user_factory):
    owner = user_factory('owner')

    household, invite = repo.create_household(owner.id, 'Main House')

    membership = HouseholdMember.query.filter_by(user_id=owner.id).first()
    stored_invite = HouseholdInvite.query.filter_by(household_id=household.id).first()

    assert household.name == 'Main House'
    assert membership is not None
    assert membership.household_id == household.id
    assert stored_invite is not None
    assert invite.code == stored_invite.code
    assert len(invite.code) == 8
    assert invite.is_active is True


def test_join_household_by_code_rejects_expired_invites(repo, user_factory):
    owner = user_factory('owner')
    joiner = user_factory('joiner')
    household, invite = repo.create_household(owner.id, 'Expired House')

    invite.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    repo.session.commit()

    joined_household, status = repo.join_household_by_code(joiner.id, invite.code)

    assert joined_household is None
    assert status == 'expired'
    assert HouseholdMember.query.filter_by(user_id=joiner.id, household_id=household.id).first() is None


def test_join_household_by_code_rejects_user_already_in_household(repo, user_factory):
    owner = user_factory('owner')
    joiner = user_factory('joiner')
    another_owner = user_factory('another-owner')

    original_household, _ = repo.create_household(owner.id, 'Original House')
    new_household, invite = repo.create_household(another_owner.id, 'New House')

    repo.session.add(HouseholdMember(household_id=original_household.id, user_id=joiner.id))
    repo.session.commit()

    joined_household, status = repo.join_household_by_code(joiner.id, invite.code)

    assert joined_household is None
    assert status == 'already_in_household'
    assert HouseholdMember.query.filter_by(user_id=joiner.id, household_id=new_household.id).first() is None


def test_leave_household_removes_membership_when_other_members_remain(repo, user_factory):
    owner = user_factory('owner')
    joiner = user_factory('joiner')
    household, invite = repo.create_household(owner.id, 'Main House')
    repo.join_household_by_code(joiner.id, invite.code)

    household_name, status = repo.leave_household(joiner.id)

    assert status == 'ok'
    assert household_name == 'Main House'
    assert HouseholdMember.query.filter_by(user_id=joiner.id).first() is None
    assert Household.query.get(household.id) is not None


def test_leave_household_deletes_empty_household(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Solo House')

    household_name, status = repo.leave_household(owner.id)

    assert status == 'ok'
    assert household_name == 'Solo House'
    assert HouseholdMember.query.filter_by(user_id=owner.id).first() is None
    assert Household.query.get(household.id) is None


def test_create_expense_rounds_to_currency_precision(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Budget House')

    expense = repo.create_expense(household.id, owner.id, 'Utilities', 'March bill', '19.999')

    assert expense is not None
    assert expense.cost == Decimal('20.00')


def test_create_expense_returns_none_for_invalid_amount(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Budget House')

    expense = repo.create_expense(household.id, owner.id, 'Utilities', 'March bill', 'nope')

    assert expense is None


def test_update_and_delete_expense(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Budget House')
    expense = repo.create_expense(household.id, owner.id, 'TV', 'Living room', '299.99')

    updated_expense, status = repo.update_expense(household.id, expense.id, 'TV Stand', 'Media console', '149.50')

    assert status == 'ok'
    assert updated_expense.title == 'TV Stand'
    assert updated_expense.description == 'Media console'
    assert updated_expense.cost == Decimal('149.50')
    assert repo.delete_expense(household.id, expense.id) is True
    assert repo.list_expenses(household.id) == []


def test_inventory_item_crud(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Supply House')

    item = repo.create_inventory_item(household.id, owner.id, 'Toilet paper', 'good')
    updated_item, status = repo.update_inventory_item(household.id, item.id, 'Toilet paper', 'low')

    assert item is not None
    assert status == 'ok'
    assert updated_item.inventory_level == 'low'
    assert [stored_item.name for stored_item in repo.list_inventory_items(household.id)] == ['Toilet paper']
    assert repo.delete_inventory_item(household.id, item.id) is True
    assert repo.list_inventory_items(household.id) == []


def test_inventory_items_are_sorted_by_urgency_then_name(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Supply House')

    repo.create_inventory_item(household.id, owner.id, 'Ziploc bags', 'good')
    repo.create_inventory_item(household.id, owner.id, 'Dish soap', 'out')
    repo.create_inventory_item(household.id, owner.id, 'Paper towels', 'low')
    repo.create_inventory_item(household.id, owner.id, 'Batteries', 'out')

    ordered_items = repo.list_inventory_items(household.id)

    assert [(item.name, item.inventory_level) for item in ordered_items] == [
        ('Batteries', 'out'),
        ('Dish soap', 'out'),
        ('Paper towels', 'low'),
        ('Ziploc bags', 'good'),
    ]


def test_set_grocery_contribution_updates_existing_value(repo, user_factory):
    owner = user_factory('owner')
    joiner = user_factory('joiner')
    household, _ = repo.create_household(owner.id, 'Budget House')
    repo.session.add(HouseholdMember(household_id=household.id, user_id=joiner.id))
    repo.session.commit()

    first_contribution, first_status = repo.set_grocery_contribution(household.id, owner.id, '40')
    second_contribution, second_status = repo.set_grocery_contribution(household.id, owner.id, '62.75')
    rows = repo.list_grocery_budget_rows(household.id)
    amounts_by_username = {row.username: row.amount for row in rows}

    assert first_status == 'ok'
    assert second_status == 'ok'
    assert first_contribution.id == second_contribution.id
    assert amounts_by_username == {'joiner': None, 'owner': Decimal('62.75')}


def test_get_chat_messages_returns_chronological_page(repo, user_factory):
    owner = user_factory('owner')
    household, _ = repo.create_household(owner.id, 'Chat House')

    first, _ = repo.create_chat_message(household.id, owner.id, 'first')
    second, _ = repo.create_chat_message(household.id, owner.id, 'second')
    third, _ = repo.create_chat_message(household.id, owner.id, 'third')

    page = repo.get_chat_messages(household.id, limit=2)
    before_page = repo.get_chat_messages(household.id, limit=5, before=str(third.id))

    assert [message.body for message in page] == ['second', 'third']
    assert [message.body for message in before_page] == ['first', 'second']
    assert [message.id for message in page] == sorted(message.id for message in page)


def test_create_chat_message_can_reply_to_existing_message(repo, user_factory):
    owner = user_factory('owner-chat-reply')
    household, _ = repo.create_household(owner.id, 'Reply House')
    original, _ = repo.create_chat_message(household.id, owner.id, 'original')

    reply, status = repo.create_chat_message(
        household.id,
        owner.id,
        'reply',
        reply_to_message_id=original.id,
    )

    assert status == 'ok'
    assert reply.reply_to_message_id == original.id


def test_toggle_chat_reaction_adds_and_removes_reaction(repo, user_factory):
    owner = user_factory('owner-chat-react')
    household, _ = repo.create_household(owner.id, 'Reaction House')
    message, _ = repo.create_chat_message(household.id, owner.id, 'hello')

    _, added_status = repo.toggle_chat_reaction(household.id, message.id, owner.id, '👍')
    _, removed_status = repo.toggle_chat_reaction(household.id, message.id, owner.id, '👍')

    assert added_status == 'added'
    assert removed_status == 'removed'
    assert repo.get_chat_reactions_for_messages([message.id]) == []


def test_add_friend_handles_missing_self_duplicate_and_success(repo, user_factory):
    owner = user_factory('owner')
    friend = user_factory('friend')

    missing_friend, missing_status = repo.add_friend(owner.id, 'missing')
    self_friend, self_status = repo.add_friend(owner.id, owner.username)
    added_friend, added_status = repo.add_friend(owner.id, friend.username)
    duplicate_friend, duplicate_status = repo.add_friend(owner.id, friend.username)

    assert missing_friend is None
    assert missing_status == 'missing'
    assert self_friend is None
    assert self_status == 'self'
    assert added_friend.id == friend.id
    assert added_status == 'ok'
    assert duplicate_friend.id == friend.id
    assert duplicate_status == 'exists'


def test_create_user_persists_lookupable_record(repo):
    user = repo.create_user('Alice Smith', 'alice', 'hash-value', email='alice@example.com')

    fetched_by_username = repo.get_user_by_username('alice')
    fetched_by_id = repo.get_user_by_id(user.id)

    assert fetched_by_username is not None
    assert fetched_by_id is not None
    assert fetched_by_username.id == user.id
    assert fetched_by_id.email == 'alice@example.com'
    assert User.query.count() == 1


def test_update_user_theme_preference_persists_per_user(repo, user_factory):
    first_user = user_factory('alpha')
    second_user = user_factory('bravo')

    updated_user = repo.update_user_theme_preference(first_user.id, 'dark')

    assert updated_user is not None
    assert updated_user.theme_preference == 'dark'
    assert repo.get_user_by_id(first_user.id).theme_preference == 'dark'
    assert repo.get_user_by_id(second_user.id).theme_preference == 'system'
