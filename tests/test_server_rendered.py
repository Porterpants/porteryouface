import re
from datetime import datetime, timedelta, timezone

import db.helpers
from services.repository import Repository


def _create_logged_in_household(client):
    signup_resp = client.post(
        '/login',
        data={
            'type': 'Create',
            'full_name': 'Owner Person',
            'email': 'owner@example.com',
            'username': 'owner-view',
            'password': 'SecretPass123',
        },
        follow_redirects=True,
    )
    assert signup_resp.status_code == 200

    create_resp = client.post(
        '/household/create',
        data={'name': 'Main House'},
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    return create_resp


def test_dashboard_shows_household_members_from_main_path(client):
    owner_page = _create_logged_in_household(client)
    assert b'Invite code:' in owner_page.data

    client.post('/auth/logout')

    join_signup = client.post(
        '/auth/signup',
        json={'name': 'Joiner Person', 'username': 'joiner-view', 'password': 'JoinPass123'},
    )
    assert join_signup.status_code == 201

    owner_home = client.post('/auth/login', json={'username': 'owner-view', 'password': 'SecretPass123'})
    assert owner_home.status_code == 200

    household_resp = client.get('/households/me')
    invite_code = household_resp.get_json()['data']['household']['invite_code']

    client.post('/auth/logout')
    client.post('/auth/login', json={'username': 'joiner-view', 'password': 'JoinPass123'})
    client.post('/households/join', json={'code': invite_code})

    page = client.get('/')
    assert page.status_code == 200
    assert b'Main House' in page.data
    assert b'owner-view' in page.data
    assert b'joiner-view' in page.data

    
def test_homepage_no_longer_depends_on_legacy_db_loader(client, monkeypatch):
    _create_logged_in_household(client)

    def explode():
        raise AssertionError('legacy TinyDB loader should not be called')

    monkeypatch.setattr(db.helpers, 'load_db', explode)

    page = client.get('/')
    assert page.status_code == 200
    assert b'Welcome, Owner Person!' in page.data
    assert b'A billion dollars' not in page.data


def test_homepage_renders_recent_message_timestamps(client, app):
    _create_logged_in_household(client)

    with client.session_transaction() as session:
        user_id = session['user_id']

    with app.app_context():
        repo = Repository()
        household = repo.get_household_for_user(user_id)
        repo.create_chat_message(household.id, user_id, 'Testing timezone-safe timestamps')

    page = client.get('/')
    assert page.status_code == 200
    assert b'Testing timezone-safe timestamps' in page.data


def test_chatroom_page_supports_replies_and_reactions(client, app):
    _create_logged_in_household(client)

    with client.session_transaction() as session:
        user_id = session['user_id']

    with app.app_context():
        repo = Repository()
        household = repo.get_household_for_user(user_id)
        original, _ = repo.create_chat_message(household.id, user_id, 'First chat message')
        original_id = original.id

    reply_resp = client.post(
        '/general-anonymous-vote-chatrooms',
        data={'body': 'Replying now', 'reply_to_message_id': str(original_id)},
        follow_redirects=True,
    )
    assert reply_resp.status_code == 200
    assert b'Replying to' in reply_resp.data
    assert b'First chat message' in reply_resp.data
    assert b'Replying now' in reply_resp.data

    reaction_resp = client.post(
        f'/general-anonymous-vote-chatrooms/reactions/{original_id}',
        data={'emoji': '👍'},
        follow_redirects=True,
    )
    assert reaction_resp.status_code == 200
    assert b'Reaction added.' in reaction_resp.data
    assert '👍 1'.encode('utf-8') in reaction_resp.data


def test_leave_household_redirects_user_back_to_empty_state(client):
    _create_logged_in_household(client)

    leave_resp = client.post('/household/leave', follow_redirects=True)

    assert leave_resp.status_code == 200
    assert b'You left Main House.' in leave_resp.data
    assert b'You are not in a household yet.' in leave_resp.data


def test_settings_page_lists_theme_preferences_in_expected_order(client):
    _create_logged_in_household(client)

    page = client.get('/settings')

    assert page.status_code == 200
    assert page.data.find(b'Use system time') < page.data.find(b'Always use light mode')
    assert page.data.find(b'Always use light mode') < page.data.find(b'Always use dark mode')


def test_settings_page_saves_theme_preference_per_user(client, app):
    _create_logged_in_household(client)

    with client.session_transaction() as session:
        owner_user_id = session['user_id']

    save_resp = client.post(
        '/settings',
        data={'theme_preference': 'dark'},
        follow_redirects=True,
    )

    assert save_resp.status_code == 200
    assert b'Settings saved.' in save_resp.data
    assert re.search(rb'<input[^>]*id="theme_preference_dark"[^>]*checked', save_resp.data)

    client.post('/auth/logout')
    signup_resp = client.post(
        '/auth/signup',
        json={'name': 'Second User', 'username': 'second-user', 'password': 'SecondPass123'},
    )
    assert signup_resp.status_code == 201

    with app.app_context():
        repo = Repository()
        owner = repo.get_user_by_id(owner_user_id)
        second_user = repo.get_user_by_username('second-user')

        assert owner.theme_preference == 'dark'
        assert second_user.theme_preference == 'system'


def test_login_screen_forces_light_theme_after_logout(client):
    _create_logged_in_household(client)

    page = client.post('/logout', follow_redirects=True)

    assert page.status_code == 200
    assert b'const serverThemePreference = "light";' in page.data


def test_expenses_page_supports_inventory_purchases_and_grocery_budget(client, app):
    _create_logged_in_household(client)

    inventory_resp = client.post(
        '/ui/expenses',
        data={'action': 'create_inventory_item', 'name': 'Toilet paper', 'inventory_level': 'good'},
        follow_redirects=True,
    )
    purchase_resp = client.post(
        '/ui/expenses',
        data={
            'action': 'create_purchase',
            'title': 'Couch',
            'description': 'Living room sectional',
            'cost': '350.00',
        },
        follow_redirects=True,
    )
    contribution_resp = client.post(
        '/ui/expenses',
        data={'action': 'set_grocery_contribution', 'amount': '45.50'},
        follow_redirects=True,
    )

    assert inventory_resp.status_code == 200
    assert purchase_resp.status_code == 200
    assert contribution_resp.status_code == 200

    with client.session_transaction() as session:
        user_id = session['user_id']

    with app.app_context():
        repo = Repository()
        household = repo.get_household_for_user(user_id)
        inventory_item = repo.list_inventory_items(household.id)[0]
        purchase = repo.list_expenses(household.id)[0]

    update_inventory_resp = client.post(
        '/ui/expenses',
        data={
            'action': 'update_inventory_item',
            'item_id': inventory_item.id,
            'name': 'Toilet paper',
            'inventory_level': 'low',
        },
        follow_redirects=True,
    )
    update_purchase_resp = client.post(
        '/ui/expenses',
        data={
            'action': 'update_purchase',
            'expense_id': purchase.id,
            'title': 'Couch',
            'description': 'Sectional with chaise',
            'cost': '425.00',
        },
        follow_redirects=True,
    )
    delete_inventory_resp = client.post(f'/ui/expenses/inventory/{inventory_item.id}/delete', follow_redirects=True)

    assert update_inventory_resp.status_code == 200
    assert update_purchase_resp.status_code == 200
    assert delete_inventory_resp.status_code == 200
    assert b'Inventory item deleted.' in delete_inventory_resp.data
    assert b'Couch' in delete_inventory_resp.data
    assert b'$425.00' in delete_inventory_resp.data
    assert b'Owner Person' in delete_inventory_resp.data
    assert b'$45.50' in delete_inventory_resp.data
    assert b'rh-grocery-table' in delete_inventory_resp.data
    assert b'rh-inventory-badge--medium' in update_inventory_resp.data
    assert re.search(rb'rh-inventory-badge--medium[^>]*>\s*MEDIUM\s*<', update_inventory_resp.data)
    assert b'id="purchase_description_' in update_purchase_resp.data
    assert b'<textarea' in update_purchase_resp.data

    with app.app_context():
        repo = Repository()
        household = repo.get_household_for_user(user_id)
        assert repo.list_inventory_items(household.id) == []


def test_expenses_page_lists_inventory_by_urgency(client):
    _create_logged_in_household(client)

    client.post(
        '/ui/expenses',
        data={'action': 'create_inventory_item', 'name': 'Trash bags', 'inventory_level': 'good'},
        follow_redirects=True,
    )
    client.post(
        '/ui/expenses',
        data={'action': 'create_inventory_item', 'name': 'Dish soap', 'inventory_level': 'out'},
        follow_redirects=True,
    )
    client.post(
        '/ui/expenses',
        data={'action': 'create_inventory_item', 'name': 'Paper towels', 'inventory_level': 'low'},
        follow_redirects=True,
    )

    page = client.get('/ui/expenses')

    assert page.status_code == 200
    assert page.data.find(b'Dish soap') < page.data.find(b'Paper towels')
    assert page.data.find(b'Paper towels') < page.data.find(b'Trash bags')


def test_events_page_renders_fullcalendar_for_household(client):
    _create_logged_in_household(client)

    page = client.get('/ui/events')

    assert page.status_code == 200
    assert b'Household Calendar' in page.data
    assert b'id="householdCalendar"' in page.data
    assert b'fullcalendar@' in page.data
    assert b'data-events-url="/events"' in page.data


def test_chores_page_shows_assignee_and_scope_filters(client):
    _create_logged_in_household(client)

    client.post('/auth/logout')
    client.post(
        '/auth/signup',
        json={'name': 'Jamie Roommate', 'username': 'jamie-page', 'password': 'JoinPass123'},
    )
    owner_home = client.post('/auth/login', json={'username': 'owner-view', 'password': 'SecretPass123'})
    assert owner_home.status_code == 200

    household_resp = client.get('/households/me')
    invite_code = household_resp.get_json()['data']['household']['invite_code']

    client.post('/auth/logout')
    client.post('/auth/login', json={'username': 'jamie-page', 'password': 'JoinPass123'})
    client.post('/households/join', json={'code': invite_code})

    members_resp = client.get('/households/me/members')
    members = members_resp.get_json()['data']['members']
    jamie_id = next(member['id'] for member in members if member['username'] == 'jamie-page')

    create_resp = client.post(
        '/ui/chores',
        data={
            'title': 'Load dishwasher',
            'description': 'Run tonight',
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b'My tasks' in create_resp.data
    assert b'Household tasks' in create_resp.data

    assign_resp = client.post(
        '/ui/chores/1/assign',
        data={'assigned_to_user_id': str(jamie_id), 'scope': 'all'},
        follow_redirects=True,
    )
    assert assign_resp.status_code == 200
    assert b'Jamie Roommate' in assign_resp.data
    assert b'Chore Champions' in assign_resp.data

    client.post(
        '/ui/chores',
        data={
            'title': 'Vacuum hallway',
            'description': '',
        },
        follow_redirects=True,
    )

    personal_page = client.get('/ui/chores?scope=personal')
    assert personal_page.status_code == 200
    assert b'Load dishwasher' in personal_page.data
    assert b'Vacuum hallway' not in personal_page.data

    household_page = client.get('/ui/chores?scope=household')
    assert household_page.status_code == 200
    assert b'Vacuum hallway' in household_page.data
    assert b'Load dishwasher' not in household_page.data


def test_chores_page_supports_assign_edit_and_delete_actions(client):
    chores_page = _create_logged_in_household(client)
    assert chores_page.status_code == 200

    client.post('/auth/logout')
    client.post(
        '/auth/signup',
        json={'name': 'Taylor Roommate', 'username': 'taylor-page', 'password': 'JoinPass123'},
    )
    owner_home = client.post('/auth/login', json={'username': 'owner-view', 'password': 'SecretPass123'})
    assert owner_home.status_code == 200
    household_resp = client.get('/households/me')
    invite_code = household_resp.get_json()['data']['household']['invite_code']

    client.post('/auth/logout')
    client.post('/auth/login', json={'username': 'taylor-page', 'password': 'JoinPass123'})
    client.post('/households/join', json={'code': invite_code})

    create_resp = client.post(
        '/ui/chores',
        data={'title': 'Clean stove', 'description': 'Use degreaser'},
        follow_redirects=True,
    )
    assert create_resp.status_code == 200

    members_resp = client.get('/households/me/members')
    members = members_resp.get_json()['data']['members']
    taylor_id = next(member['id'] for member in members if member['username'] == 'taylor-page')

    assign_resp = client.post(
        '/ui/chores/1/assign',
        data={'assigned_to_user_id': str(taylor_id), 'scope': 'all'},
        follow_redirects=True,
    )
    assert assign_resp.status_code == 200
    assert b'Taylor Roommate' in assign_resp.data

    edit_resp = client.post(
        '/ui/chores/1/edit',
        data={'title': 'Clean the stove', 'description': 'Top and burners', 'scope': 'all'},
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b'Clean the stove' in edit_resp.data
    assert b'Top and burners' in edit_resp.data

    delete_resp = client.post(
        '/ui/chores/1/delete',
        data={'scope': 'all'},
        follow_redirects=True,
    )
    assert delete_resp.status_code == 200
    assert b'Clean the stove' not in delete_resp.data


def test_chores_page_shows_due_priority_and_filter_controls(client):
    today = datetime.now(timezone.utc).date()
    tomorrow = today + timedelta(days=1)

    _create_logged_in_household(client)

    create_resp = client.post(
        '/ui/chores',
        data={
            'title': 'Take out trash',
            'description': 'Bins tonight',
            'priority': 'high',
            'due_date': today.isoformat(),
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b'HIGH' in create_resp.data
    assert b'Due: Today' in create_resp.data
    assert b'Overdue' in create_resp.data or b'Due today' in create_resp.data

    create_second = client.post(
        '/ui/chores',
        data={
            'title': 'Clean fridge',
            'description': '',
            'priority': 'low',
            'due_date': tomorrow.isoformat(),
        },
        follow_redirects=True,
    )
    assert create_second.status_code == 200

    sorted_page = client.get('/ui/chores?sort=priority&filter=due_today')
    assert sorted_page.status_code == 200
    assert b'Take out trash' in sorted_page.data
    assert b'Clean fridge' not in sorted_page.data
