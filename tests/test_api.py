from datetime import datetime, timedelta, timezone


def test_signup_and_login(client):
    signup_resp = client.post(
        '/auth/signup',
        json={
            'name': 'Alice Smith',
            'email': 'alice@example.com',
            'username': 'alice',
            'password': 'SecretPass123',
        },
    )

    assert signup_resp.status_code == 201
    signup_data = signup_resp.get_json()
    assert signup_data['ok'] is True
    assert signup_data['data']['user']['username'] == 'alice'

    logout_resp = client.post('/auth/logout')
    assert logout_resp.status_code == 200

    login_resp = client.post('/auth/login', json={'username': 'alice', 'password': 'SecretPass123'})
    assert login_resp.status_code == 200
    login_data = login_resp.get_json()
    assert login_data['ok'] is True
    assert login_data['data']['user']['name'] == 'Alice Smith'


def test_household_join_with_invite_code(client):
    owner_signup = client.post(
        '/auth/signup',
        json={'name': 'Owner', 'username': 'owner', 'password': 'OwnerPass123'},
    )
    assert owner_signup.status_code == 201

    create_household = client.post('/households', json={'name': 'Main House'})
    assert create_household.status_code == 201
    invite_code = create_household.get_json()['data']['invite_code']

    client.post('/auth/logout')

    joiner_signup = client.post(
        '/auth/signup',
        json={'name': 'Joiner', 'username': 'joiner', 'password': 'JoinPass123'},
    )
    assert joiner_signup.status_code == 201

    join_resp = client.post('/households/join', json={'code': invite_code})
    assert join_resp.status_code == 200

    members_resp = client.get('/households/me/members')
    assert members_resp.status_code == 200
    members = members_resp.get_json()['data']['members']
    usernames = {member['username'] for member in members}
    assert usernames == {'owner', 'joiner'}


def test_leave_household_removes_current_user_membership(client):
    owner_signup = client.post(
        '/auth/signup',
        json={'name': 'Owner', 'username': 'owner-leave', 'password': 'OwnerPass123'},
    )
    assert owner_signup.status_code == 201

    create_household = client.post('/households', json={'name': 'Main House'})
    invite_code = create_household.get_json()['data']['invite_code']

    client.post('/auth/logout')

    joiner_signup = client.post(
        '/auth/signup',
        json={'name': 'Joiner', 'username': 'joiner-leave', 'password': 'JoinPass123'},
    )
    assert joiner_signup.status_code == 201

    join_resp = client.post('/households/join', json={'code': invite_code})
    assert join_resp.status_code == 200

    leave_resp = client.post('/households/leave')
    assert leave_resp.status_code == 200
    assert leave_resp.get_json()['data']['left_household'] == 'Main House'

    after_leave_resp = client.get('/households/me')
    assert after_leave_resp.status_code == 403
    assert after_leave_resp.get_json()['error']['code'] == 'household_required'


def test_post_household_chat_message(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'owner2', 'password': 'OwnerPass123'})
    create_household = client.post('/households', json={'name': 'Chat House'})
    assert create_household.status_code == 201

    post_resp = client.post('/chat/messages', json={'body': 'Hello household'})
    assert post_resp.status_code == 201
    body = post_resp.get_json()['data']['message']
    assert body['body'] == 'Hello household'

    list_resp = client.get('/chat/messages?limit=10')
    assert list_resp.status_code == 200
    messages = list_resp.get_json()['data']['messages']
    assert len(messages) == 1
    assert messages[0]['body'] == 'Hello household'


def test_post_household_chat_reply_and_reaction(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'owner-chat-api', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Chat House Reply'})

    first_resp = client.post('/chat/messages', json={'body': 'Original message'})
    first_message = first_resp.get_json()['data']['message']

    reply_resp = client.post(
        '/chat/messages',
        json={'body': 'Reply message', 'reply_to_message_id': first_message['id']},
    )
    assert reply_resp.status_code == 201
    reply_message = reply_resp.get_json()['data']['message']
    assert reply_message['reply_to']['id'] == first_message['id']
    assert reply_message['reply_to']['body'] == 'Original message'

    reaction_resp = client.post(
        f"/chat/messages/{first_message['id']}/reactions",
        json={'emoji': '👍'},
    )
    assert reaction_resp.status_code == 200
    assert reaction_resp.get_json()['data']['status'] == 'added'
    serialized_message = reaction_resp.get_json()['data']['message']
    assert serialized_message['reactions'] == [
        {'emoji': '👍', 'count': 1, 'reacted_by_current_user': True}
    ]


def test_list_expenses_returns_created_expenses(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'expense-owner', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Budget House'})

    first_resp = client.post('/expenses', json={'title': 'Trash bags', 'description': 'Bulk pack', 'cost': '11.50'})
    second_resp = client.post('/expenses', json={'title': 'Paper towels', 'description': 'Restock', 'cost': '18.75'})

    assert first_resp.status_code == 201
    assert second_resp.status_code == 201

    list_resp = client.get('/expenses')
    assert list_resp.status_code == 200

    expenses = list_resp.get_json()['data']['expenses']
    assert [expense['title'] for expense in expenses] == ['Paper towels', 'Trash bags']
    assert expenses[0]['cost'] == '18.75'


def test_events_upcoming_returns_future_events_in_order(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'event-owner', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Event House'})

    later = client.post(
        '/events',
        json={'title': 'Movie Night', 'start_time': '2030-05-03T02:00:00Z'},
    )
    earlier = client.post(
        '/events',
        json={'title': 'Rent Review', 'start_time': '2030-05-01T18:30:00Z'},
    )

    assert later.status_code == 201
    assert earlier.status_code == 201

    list_resp = client.get('/events/upcoming')
    assert list_resp.status_code == 200

    events = list_resp.get_json()['data']['events']
    assert [event['title'] for event in events] == ['Rent Review', 'Movie Night']


def test_household_calendar_events_are_shared_and_editable(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'calendar-owner', 'password': 'OwnerPass123'})
    create_household = client.post('/households', json={'name': 'Calendar House'})
    invite_code = create_household.get_json()['data']['invite_code']

    create_resp = client.post(
        '/events',
        json={
            'title': 'Lease signing',
            'description': 'Bring IDs',
            'start_time': '2030-06-01T18:00:00Z',
            'end_time': '2030-06-01T19:00:00Z',
        },
    )
    assert create_resp.status_code == 201
    event_id = create_resp.get_json()['data']['event']['id']

    client.post('/auth/logout')
    client.post('/auth/signup', json={'name': 'Roommate', 'username': 'calendar-roommate', 'password': 'JoinPass123'})
    client.post('/households/join', json={'code': invite_code})

    list_resp = client.get('/events?start=2030-06-01T00:00:00Z&end=2030-06-02T00:00:00Z')
    assert list_resp.status_code == 200
    events = list_resp.get_json()['data']['events']
    assert events[0]['id'] == event_id
    assert events[0]['title'] == 'Lease signing'
    assert events[0]['start'] == '2030-06-01T18:00:00+00:00'

    update_resp = client.put(
        f'/events/{event_id}',
        json={
            'title': 'Lease review',
            'description': 'Bring IDs and deposit',
            'start_time': '2030-06-01T20:00:00Z',
            'end_time': '2030-06-01T21:00:00Z',
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.get_json()['data']['event']
    assert updated['title'] == 'Lease review'
    assert updated['description'] == 'Bring IDs and deposit'

    delete_resp = client.delete(f'/events/{event_id}')
    assert delete_resp.status_code == 200

    after_delete_resp = client.get('/events?start=2030-06-01T00:00:00Z&end=2030-06-02T00:00:00Z')
    assert after_delete_resp.get_json()['data']['events'] == []


def test_household_calendar_events_are_hidden_from_other_households(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'calendar-private', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Private House'})
    create_resp = client.post(
        '/events',
        json={'title': 'Private Event', 'start_time': '2030-07-01T18:00:00Z'},
    )
    event_id = create_resp.get_json()['data']['event']['id']

    client.post('/auth/logout')
    client.post('/auth/signup', json={'name': 'Other Owner', 'username': 'calendar-other', 'password': 'OtherPass123'})
    client.post('/households', json={'name': 'Other House'})

    list_resp = client.get('/events?start=2030-07-01T00:00:00Z&end=2030-07-02T00:00:00Z')
    assert list_resp.status_code == 200
    assert list_resp.get_json()['data']['events'] == []

    update_resp = client.put(
        f'/events/{event_id}',
        json={'title': 'Nope', 'start_time': '2030-07-01T19:00:00Z'},
    )
    assert update_resp.status_code == 404


def test_complete_chore_conflict_returns_409(client):
    client.post('/auth/signup', json={'name': 'Owner', 'username': 'chore-owner', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Chore House'})

    chore_resp = client.post('/chores', json={'title': 'Clean kitchen'})
    chore_id = chore_resp.get_json()['data']['chore']['id']

    first_completion = client.post(f'/chores/{chore_id}/complete')
    second_completion = client.post(f'/chores/{chore_id}/complete')

    assert first_completion.status_code == 200
    assert second_completion.status_code == 409
    assert second_completion.get_json()['error']['code'] == 'already_completed'


def test_create_and_filter_assigned_chores(client):
    client.post('/auth/signup', json={'name': 'Owner Person', 'username': 'owner-chores', 'password': 'OwnerPass123'})
    create_household = client.post('/households', json={'name': 'Assignment House'})
    invite_code = create_household.get_json()['data']['invite_code']

    client.post('/auth/logout')
    client.post('/auth/signup', json={'name': 'Jamie Roommate', 'username': 'jamie-chores', 'password': 'JoinPass123'})
    client.post('/households/join', json={'code': invite_code})

    members_resp = client.get('/households/me/members')
    members = members_resp.get_json()['data']['members']
    jamie_id = next(member['id'] for member in members if member['username'] == 'jamie-chores')

    household_resp = client.post(
        '/chores',
        json={'title': 'Take out trash', 'description': 'Before pickup', 'assigned_to_user_id': jamie_id},
    )
    assert household_resp.status_code == 201
    created = household_resp.get_json()['data']['chore']
    assert created['assigned_to_user_id'] == jamie_id
    assert created['assigned_to']['username'] == 'jamie-chores'

    unassigned_resp = client.post('/chores', json={'title': 'Wipe counters'})
    assert unassigned_resp.status_code == 201

    personal_resp = client.get('/chores?scope=personal')
    assert personal_resp.status_code == 200
    personal = personal_resp.get_json()['data']['chores']
    assert [chore['title'] for chore in personal] == ['Take out trash']

    household_only_resp = client.get('/chores?scope=household')
    assert household_only_resp.status_code == 200
    household_only = household_only_resp.get_json()['data']['chores']
    assert [chore['title'] for chore in household_only] == ['Wipe counters']


def test_chores_support_due_dates_priorities_and_sorting(client):
    today = datetime.now(timezone.utc).date()
    tomorrow = today + timedelta(days=1)

    client.post('/auth/signup', json={'name': 'Owner Person', 'username': 'priority-owner', 'password': 'OwnerPass123'})
    client.post('/households', json={'name': 'Urgency House'})

    today_resp = client.post(
        '/chores',
        json={'title': 'Take out trash', 'priority': 'high', 'due_date': today.isoformat()},
    )
    tomorrow_resp = client.post(
        '/chores',
        json={'title': 'Fold laundry', 'priority': 'low', 'due_date': tomorrow.isoformat()},
    )

    assert today_resp.status_code == 201
    assert tomorrow_resp.status_code == 201
    assert today_resp.get_json()['data']['chore']['priority'] == 'high'
    assert today_resp.get_json()['data']['chore']['due_date'] == today.isoformat()

    due_today_resp = client.get('/chores?filter=due_today')
    assert due_today_resp.status_code == 200
    due_today = due_today_resp.get_json()['data']['chores']
    assert [chore['title'] for chore in due_today] == ['Take out trash']

    priority_resp = client.get('/chores?sort=priority')
    assert priority_resp.status_code == 200
    priority_sorted = priority_resp.get_json()['data']['chores']
    assert [chore['title'] for chore in priority_sorted] == ['Take out trash', 'Fold laundry']
