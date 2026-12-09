from datetime import datetime, time, timezone
from decimal import Decimal

import flask

from handlers import site_copy
from handlers.session_utils import log_in_user, log_out_user
from models import (
    ChatMessage,
    HouseholdInvite,
    INVENTORY_LEVEL_GOOD,
    INVENTORY_LEVEL_LOW,
    INVENTORY_LEVEL_OUT,
    THEME_PREFERENCE_DARK,
    THEME_PREFERENCE_LIGHT,
    THEME_PREFERENCE_SYSTEM,
    User,
)
from services.auth import authenticate_user, hash_password, verify_password
from services.repository import CHAT_REACTION_EMOJIS, Repository


blueprint = flask.Blueprint('login', __name__)

INVENTORY_LEVEL_OPTIONS = (
    (INVENTORY_LEVEL_GOOD, 'GOOD'),
    (INVENTORY_LEVEL_LOW, 'LOW'),
    (INVENTORY_LEVEL_OUT, 'OUT'),
)

THEME_PREFERENCE_OPTIONS = (
    (
        THEME_PREFERENCE_SYSTEM,
        'Use system time',
        'Follow your device clock with light mode during the day and dark mode at night.',
    ),
    (
        THEME_PREFERENCE_LIGHT,
        'Always use light mode',
        'Keep the interface in light mode all day.',
    ),
    (
        THEME_PREFERENCE_DARK,
        'Always use dark mode',
        'Keep the interface in dark mode all day.',
    ),
)


def _get_repo():
    return Repository()


def _get_logged_in_user():
    user_id = flask.session.get('user_id')
    if not user_id:
        return None
    return _get_repo().get_user_by_id(user_id)


def _require_logged_in_user():
    user = _get_logged_in_user()
    if user:
        return user

    flask.flash('You must be logged in to do that.', 'danger')
    return None


def _current_household(repo, user):
    membership = repo.get_membership(user.id)
    household = repo.get_household_for_user(user.id) if membership else None
    invite = None
    if household:
        invite = (
            HouseholdInvite.query.filter_by(household_id=household.id, is_active=True)
            .order_by(HouseholdInvite.created_at.desc())
            .first()
        )
    return membership, household, invite


def _dashboard_context(user):
    repo = _get_repo()
    membership, household, invite = _current_household(repo, user)

    members = []
    messages = []
    chores = []
    leaderboard = []
    expenses = []
    events = []
    username_by_id = {}

    if household:
        members = repo.list_household_members(household.id)
        username_by_id = {member.id: member.username for member in members}
        messages = repo.get_chat_messages(household.id, limit=20)
        chores = repo.list_chores(household.id, status='active')
        leaderboard = repo.chores_leaderboard(household.id)
        expenses = repo.list_expenses(household.id)[:10]
        events = repo.upcoming_events(household.id)[:10]

    return {
        'user': user,
        'household': household,
        'invite': invite,
        'members': members,
        'messages': messages,
        'chores': chores,
        'expenses': expenses,
        'events': events,
        'leaderboard': leaderboard,
        'username_by_id': username_by_id,
        'in_household': household is not None,
    }


def _render(template_name, **context):
    user = context.get('user')
    theme_preference = context.pop('theme_preference', None)
    if theme_preference is None and user:
        theme_preference = getattr(user, 'theme_preference', THEME_PREFERENCE_SYSTEM) or THEME_PREFERENCE_SYSTEM
    return flask.render_template(
        template_name,
        title=site_copy.title,
        subtitle=site_copy.subtitle,
        theme_preference=theme_preference,
        **context,
    )


def _serialize_chat_messages_for_template(repo, household_id, current_user_id, messages):
    message_ids = [message.id for message in messages]
    reply_ids = {message.reply_to_message_id for message in messages if message.reply_to_message_id}
    reply_rows = (
        ChatMessage.query
        .filter(ChatMessage.household_id == household_id, ChatMessage.id.in_(reply_ids))
        .all()
        if reply_ids
        else []
    )
    reply_by_id = {message.id: message for message in reply_rows}

    user_ids = {message.user_id for message in messages}
    user_ids.update(message.user_id for message in reply_rows)
    users = {user.id: user for user in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    reaction_sets_by_message = {
        message_id: {emoji: set() for emoji in CHAT_REACTION_EMOJIS}
        for message_id in message_ids
    }
    for reaction in repo.get_chat_reactions_for_messages(message_ids):
        reaction_sets_by_message[reaction.message_id][reaction.emoji].add(reaction.user_id)

    serialized = []
    for message in messages:
        reply_target = reply_by_id.get(message.reply_to_message_id)
        reactions = []
        for emoji in CHAT_REACTION_EMOJIS:
            user_ids_for_emoji = reaction_sets_by_message[message.id][emoji]
            if not user_ids_for_emoji:
                continue
            reactions.append(
                {
                    'emoji': emoji,
                    'count': len(user_ids_for_emoji),
                    'reacted_by_current_user': current_user_id in user_ids_for_emoji,
                }
            )

        serialized.append(
            {
                'id': message.id,
                'user_id': message.user_id,
                'username': users[message.user_id].username if message.user_id in users else 'Unknown',
                'body': message.body,
                'created_at': message.created_at,
                'reply_to_message_id': message.reply_to_message_id,
                'reply_to': (
                    {
                        'id': reply_target.id,
                        'username': users[reply_target.user_id].username if reply_target and reply_target.user_id in users else 'Unknown',
                        'body': reply_target.body,
                    }
                    if reply_target
                    else None
                ),
                'reactions': reactions,
            }
        )

    return serialized


def _expenses_context(repo, household, user_id):
    grocery_budget_rows = repo.list_grocery_budget_rows(household.id)
    current_contribution = repo.get_grocery_contribution(household.id, user_id)
    total_budget = sum((row.amount or Decimal('0.00') for row in grocery_budget_rows), Decimal('0.00'))
    return {
        'inventory_items': repo.list_inventory_items(household.id),
        'major_purchases': repo.list_expenses(household.id),
        'grocery_budget_rows': grocery_budget_rows,
        'grocery_budget_total': total_budget,
        'current_grocery_contribution_amount': str(current_contribution.amount) if current_contribution else '',
        'inventory_level_options': INVENTORY_LEVEL_OPTIONS,
        'current_user_id': user_id,
    }


def _avatar_text(user):
    label = (user.name or user.username or '').strip()
    parts = [part for part in label.split() if part]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if label:
        return label[:2].upper()
    return '?'


def _chores_redirect(scope='all', filter_by='all', sort_by='created'):
    params = {}
    if scope and scope != 'all':
        params['scope'] = scope
    if filter_by and filter_by != 'all':
        params['filter'] = filter_by
    if sort_by and sort_by != 'created':
        params['sort'] = sort_by
    return flask.redirect(flask.url_for('login.chores', **params))


def _leaderboard_entries(rows):
    entries = []
    leader_score = int(rows[0].completed_count) if rows else 0

    for index, row in enumerate(rows, start=1):
        score = int(row.completed_count)
        score_above = int(rows[index - 2].completed_count) if index > 1 else score
        gap_to_above = max(score_above - score, 0)
        progress_to_above = 100 if index == 1 or score_above <= 0 else max(8, round((score / score_above) * 100))
        progress_to_leader = 100 if leader_score <= 0 else max(8, round((score / leader_score) * 100))

        entries.append(
            {
                'rank': index,
                'user_id': row.user_id,
                'display_name': row.name or row.username,
                'username': row.username,
                'completed_count': score,
                'avatar_text': _avatar_text(row),
                'gap_to_above': gap_to_above,
                'progress_to_above': min(progress_to_above, 100),
                'progress_to_leader': min(progress_to_leader, 100),
                'rank_class': 'gold' if index == 1 else 'silver' if index == 2 else 'bronze' if index == 3 else 'contender',
                'xp_label': 'Leader' if index == 1 else f'{gap_to_above} behind',
            }
        )

    podium = []
    if len(entries) > 1:
        podium.append(entries[1])
    if entries:
        podium.append(entries[0])
    if len(entries) > 2:
        podium.append(entries[2])

    return entries, podium


def _parse_due_date(value):
    raw = (value or '').strip()
    if not raw:
        return None, None
    try:
        return datetime.fromisoformat(raw).date(), None
    except ValueError:
        return None, 'Due date must use YYYY-MM-DD.'


def _decorate_chore(chore, members_by_id, today):
    due_state = 'none'
    due_label = 'No due date'
    if chore.due_date:
        if chore.due_date < today and chore.status != 'completed':
            due_state = 'overdue'
            due_label = 'Overdue'
        elif chore.due_date == today:
            due_state = 'today'
            due_label = 'Today'
        elif (chore.due_date - today).days == 1:
            due_state = 'tomorrow'
            due_label = 'Tomorrow'
        else:
            due_state = 'scheduled'
            due_label = chore.due_date.strftime('%b %d')

    priority_label = chore.priority.upper()
    priority_class = f'rh-priority--{chore.priority}'
    assigned_name = None
    if chore.assigned_to_user_id and chore.assigned_to_user_id in members_by_id:
        member = members_by_id[chore.assigned_to_user_id]
        assigned_name = member.name or member.username

    return {
        'id': chore.id,
        'title': chore.title,
        'description': chore.description,
        'status': chore.status,
        'priority': chore.priority,
        'priority_label': priority_label,
        'priority_class': priority_class,
        'due_date': chore.due_date,
        'due_date_value': chore.due_date.isoformat() if chore.due_date else '',
        'due_label': due_label,
        'due_state': due_state,
        'assigned_to_user_id': chore.assigned_to_user_id,
        'assigned_name': assigned_name,
    }


def _filter_and_sort_chores(chores, members_by_id, current_user_id, filter_by, sort_by, today):
    if filter_by == 'overdue':
        chores = [chore for chore in chores if chore.status != 'completed' and chore.due_date and chore.due_date < today]
    elif filter_by == 'due_today':
        chores = [chore for chore in chores if chore.due_date == today]
    elif filter_by == 'completed':
        chores = [chore for chore in chores if chore.status == 'completed']
    elif filter_by == 'mine':
        chores = [chore for chore in chores if chore.assigned_to_user_id == current_user_id]

    priority_order = {'high': 0, 'medium': 1, 'low': 2}
    if sort_by == 'due_date':
        chores = sorted(chores, key=lambda chore: (chore.due_date is None, chore.due_date or today, chore.created_at))
    elif sort_by == 'priority':
        chores = sorted(chores, key=lambda chore: (priority_order.get(chore.priority, 3), chore.due_date is None, chore.due_date or today))
    elif sort_by == 'assigned_user':
        chores = sorted(
            chores,
            key=lambda chore: (
                chore.assigned_to_user_id is None,
                (members_by_id[chore.assigned_to_user_id].name or members_by_id[chore.assigned_to_user_id].username).lower()
                if chore.assigned_to_user_id and chore.assigned_to_user_id in members_by_id
                else '',
                chore.created_at,
            ),
        )
    else:
        chores = sorted(chores, key=lambda chore: chore.created_at, reverse=True)

    return chores


@blueprint.route('/loginscreen')
def loginscreen():
    user = _get_logged_in_user()
    if user:
        flask.flash('You are already logged in.', 'warning')
        return flask.redirect(flask.url_for('login.index'))

    return _render('login.html', theme_preference=THEME_PREFERENCE_LIGHT)


@blueprint.route('/login', methods=['POST'])
def login():
    repo = _get_repo()

    submit = flask.request.form.get('type')
    username = (flask.request.form.get('username') or '').strip()
    password = flask.request.form.get('password') or ''

    if submit == 'Create':
        full_name = (flask.request.form.get('full_name') or '').strip()
        email = (flask.request.form.get('email') or '').strip() or None

        if not full_name or not username or not password:
            flask.flash('Please provide full name, username, and password.', 'danger')
            return flask.redirect(flask.url_for('login.loginscreen'))

        if repo.get_user_by_username(username):
            flask.flash(f'Username {username} already taken!', 'danger')
            return flask.redirect(flask.url_for('login.loginscreen'))

        user = repo.create_user(
            name=full_name,
            username=username,
            password_hash=hash_password(password),
            email=email,
        )
        log_in_user(user)

        flask.flash(f'Account created! Welcome, {full_name}.', 'success')
        return flask.redirect(flask.url_for('login.index'))

    if submit == 'Delete':
        if not username or not password:
            flask.flash('Enter username and password to delete your account.', 'danger')
            return flask.redirect(flask.url_for('login.loginscreen'))

        user = repo.get_user_by_username(username)
        if not user:
            flask.flash('Delete failed. Invalid credentials.', 'danger')
            return flask.redirect(flask.url_for('login.loginscreen'))

        if not verify_password(user.password_hash, password):
            flask.flash('Delete failed. Invalid credentials.', 'danger')
            return flask.redirect(flask.url_for('login.loginscreen'))

        repo.session.delete(user)
        repo.session.commit()
        log_out_user()
        flask.flash(f'User {username} deleted successfully!', 'success')
        return flask.redirect(flask.url_for('login.loginscreen'))

    user = authenticate_user(repo, username, password)
    if not user:
        flask.flash('Invalid username or password.', 'danger')
        return flask.redirect(flask.url_for('login.loginscreen'))

    log_in_user(user)
    return flask.redirect(flask.url_for('login.index'))


@blueprint.route('/logout', methods=['POST'])
def logout():
    log_out_user()
    return flask.redirect(flask.url_for('login.loginscreen'))


@blueprint.route('/')
def index():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    return _render('feed.html', **_dashboard_context(user))


@blueprint.route('/household/join', methods=['GET', 'POST'])
def household_join():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    if flask.request.method == 'POST':
        code = (flask.request.form.get('code') or '').strip().upper()
        if not code:
            flask.flash('Invite code is required.', 'danger')
            return flask.redirect(flask.url_for('login.household_join'))

        household, status = repo.join_household_by_code(user.id, code)
        if status == 'invalid_code':
            flask.flash('Invalid household invite code.', 'danger')
            return flask.redirect(flask.url_for('login.household_join'))
        if status == 'expired':
            flask.flash('This invite code has expired.', 'danger')
            return flask.redirect(flask.url_for('login.household_join'))
        if status == 'already_in_household':
            flask.flash('You are already in a household.', 'warning')
            return flask.redirect(flask.url_for('login.index'))

        flask.flash(f'You joined {household.name}.', 'success')
        return flask.redirect(flask.url_for('login.index'))

    return _render(
        'household_form.html',
        user=user,
        mode='join',
        heading='Join a household',
        subheading='Enter an invite code from another roommate to connect to the shared household space.',
        submit_label='Join household',
    )


@blueprint.route('/household/create', methods=['GET', 'POST'])
def household_create():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    if flask.request.method == 'POST':
        name = (flask.request.form.get('name') or '').strip()
        if not name:
            flask.flash('Household name is required.', 'danger')
            return flask.redirect(flask.url_for('login.household_create'))

        if repo.get_membership(user.id):
            flask.flash('You are already in a household.', 'warning')
            return flask.redirect(flask.url_for('login.index'))

        household, invite = repo.create_household(user.id, name)
        flask.flash(f'Created {household.name}. Invite code: {invite.code}', 'success')
        return flask.redirect(flask.url_for('login.index'))

    return _render(
        'household_form.html',
        user=user,
        mode='create',
        heading='Create a household',
        subheading='Start a shared home and instantly generate an invite code for your roommates.',
        submit_label='Create household',
    )


@blueprint.route('/household/leave', methods=['POST'])
def household_leave():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    household_name, status = repo.leave_household(user.id)
    if status == 'not_in_household':
        flask.flash('You are not in a household.', 'warning')
        return flask.redirect(flask.url_for('login.index'))

    flask.flash(f'You left {household_name}.', 'success')
    return flask.redirect(flask.url_for('login.index'))


@blueprint.route('/no-household')
def no_household():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    return _render('no_household.html', user=user)


@blueprint.route('/ui/chores', methods=['GET', 'POST'])
def chores():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to manage chores.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    if flask.request.method == 'POST':
        title = (flask.request.form.get('title') or '').strip()
        description = (flask.request.form.get('description') or '').strip() or None
        priority = (flask.request.form.get('priority') or 'medium').strip().lower()
        due_date, due_date_error = _parse_due_date(flask.request.form.get('due_date'))
        if not title:
            flask.flash('Chore title is required.', 'danger')
            return flask.redirect(flask.url_for('login.chores'))
        if priority not in {'low', 'medium', 'high'}:
            flask.flash('Priority must be low, medium, or high.', 'danger')
            return flask.redirect(flask.url_for('login.chores'))
        if due_date_error:
            flask.flash(due_date_error, 'danger')
            return flask.redirect(flask.url_for('login.chores'))

        repo.create_chore(
            household.id,
            user.id,
            title,
            description,
            priority=priority,
            due_date=due_date,
        )
        flask.flash('Chore created.', 'success')
        return flask.redirect(flask.url_for('login.chores'))

    del membership
    scope = (flask.request.args.get('scope') or 'all').strip().lower()
    filter_by = (flask.request.args.get('filter') or 'all').strip().lower()
    sort_by = (flask.request.args.get('sort') or 'created').strip().lower()
    if scope not in {'all', 'personal', 'household'}:
        scope = 'all'
    if filter_by not in {'all', 'overdue', 'due_today', 'completed', 'mine'}:
        filter_by = 'all'
    if sort_by not in {'created', 'due_date', 'priority', 'assigned_user'}:
        sort_by = 'created'

    members = repo.list_household_members(household.id)
    members_by_id = {member.id: member for member in members}
    chores = repo.list_chores(
        household.id,
        assigned_to_user_id=user.id if scope == 'personal' else None,
        unassigned_only=scope == 'household',
    )
    today = datetime.now(timezone.utc).date()
    chores = _filter_and_sort_chores(chores, members_by_id, user.id, filter_by, sort_by, today)
    decorated_chores = [_decorate_chore(chore, members_by_id, today) for chore in chores]
    leaderboard = repo.chores_leaderboard(household.id)
    leaderboard_entries, leaderboard_podium = _leaderboard_entries(leaderboard)
    return _render(
        'chores.html',
        user=user,
        household=household,
        chores=decorated_chores,
        leaderboard=leaderboard,
        leaderboard_entries=leaderboard_entries,
        leaderboard_podium=leaderboard_podium,
        members=members,
        members_by_id=members_by_id,
        avatar_text_by_user_id={member.id: _avatar_text(member) for member in members},
        chore_scope=scope,
        chore_filter=filter_by,
        chore_sort=sort_by,
    )


@blueprint.route('/ui/chores/<int:chore_id>/complete', methods=['POST'])
def complete_chore(chore_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to manage chores.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    _, status = repo.complete_chore(household.id, chore_id, user.id)
    if status == 'missing':
        flask.flash('Chore not found.', 'danger')
    elif status == 'already_completed':
        flask.flash('Chore is already completed.', 'warning')
    else:
        flask.flash('Chore marked complete.', 'success')
    return _chores_redirect(
        (flask.request.form.get('scope') or 'all').strip().lower(),
        (flask.request.form.get('filter') or 'all').strip().lower(),
        (flask.request.form.get('sort') or 'created').strip().lower(),
    )


@blueprint.route('/ui/chores/<int:chore_id>/assign', methods=['POST'])
def assign_chore(chore_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to manage chores.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    scope = (flask.request.form.get('scope') or 'all').strip().lower()
    filter_by = (flask.request.form.get('filter') or 'all').strip().lower()
    sort_by = (flask.request.form.get('sort') or 'created').strip().lower()
    assigned_to_raw = (flask.request.form.get('assigned_to_user_id') or '').strip()
    assigned_to_user_id = None

    if assigned_to_raw:
        try:
            assigned_to_user_id = int(assigned_to_raw)
        except ValueError:
            flask.flash('Assigned roommate is invalid.', 'danger')
            return _chores_redirect(scope, filter_by, sort_by)

        if not repo.get_household_member_user(household.id, assigned_to_user_id):
            flask.flash('Assigned roommate must belong to your household.', 'danger')
            return _chores_redirect(scope, filter_by, sort_by)

    _, status = repo.assign_chore(household.id, chore_id, assigned_to_user_id)
    if status == 'missing':
        flask.flash('Chore not found.', 'danger')
    else:
        flask.flash('Chore assignment updated.', 'success')
    return _chores_redirect(scope, filter_by, sort_by)


@blueprint.route('/ui/chores/<int:chore_id>/edit', methods=['POST'])
def edit_chore(chore_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to manage chores.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    scope = (flask.request.form.get('scope') or 'all').strip().lower()
    filter_by = (flask.request.form.get('filter') or 'all').strip().lower()
    sort_by = (flask.request.form.get('sort') or 'created').strip().lower()
    title = (flask.request.form.get('title') or '').strip()
    description = (flask.request.form.get('description') or '').strip() or None
    priority = (flask.request.form.get('priority') or 'medium').strip().lower()
    due_date, due_date_error = _parse_due_date(flask.request.form.get('due_date'))
    if not title:
        flask.flash('Chore title is required.', 'danger')
        return _chores_redirect(scope, filter_by, sort_by)
    if priority not in {'low', 'medium', 'high'}:
        flask.flash('Priority must be low, medium, or high.', 'danger')
        return _chores_redirect(scope, filter_by, sort_by)
    if due_date_error:
        flask.flash(due_date_error, 'danger')
        return _chores_redirect(scope, filter_by, sort_by)

    _, status = repo.update_chore(household.id, chore_id, title, description, priority=priority, due_date=due_date)
    if status == 'missing':
        flask.flash('Chore not found.', 'danger')
    else:
        flask.flash('Chore updated.', 'success')
    return _chores_redirect(scope, filter_by, sort_by)


@blueprint.route('/ui/chores/<int:chore_id>/delete', methods=['POST'])
def delete_chore(chore_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to manage chores.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    scope = (flask.request.form.get('scope') or 'all').strip().lower()
    filter_by = (flask.request.form.get('filter') or 'all').strip().lower()
    sort_by = (flask.request.form.get('sort') or 'created').strip().lower()
    status = repo.delete_chore(household.id, chore_id)
    if status == 'missing':
        flask.flash('Chore not found.', 'danger')
    else:
        flask.flash('Chore deleted.', 'success')
    return _chores_redirect(scope, filter_by, sort_by)


@blueprint.route('/ui/expenses', methods=['GET', 'POST'])
def expenses():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to track expenses.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    if flask.request.method == 'POST':
        action = (flask.request.form.get('action') or 'create_purchase').strip()

        if action == 'create_purchase':
            title = (flask.request.form.get('title') or '').strip()
            description = (flask.request.form.get('description') or '').strip() or None
            cost = (flask.request.form.get('cost') or '').strip()
            if not title or not cost:
                flask.flash('Purchase title and estimated cost are required.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            expense = repo.create_expense(household.id, user.id, title, description, cost)
            if not expense:
                flask.flash('Estimated cost must be a valid non-negative amount.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            flask.flash('Household purchase created.', 'success')
            return flask.redirect(flask.url_for('login.expenses'))

        if action == 'update_purchase':
            expense_id = flask.request.form.get('expense_id', type=int)
            title = (flask.request.form.get('title') or '').strip()
            description = (flask.request.form.get('description') or '').strip() or None
            cost = (flask.request.form.get('cost') or '').strip()
            if not expense_id or not title or not cost:
                flask.flash('Purchase title and estimated cost are required.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            _, status = repo.update_expense(household.id, expense_id, title, description, cost)
            if status == 'missing':
                flask.flash('Household purchase not found.', 'danger')
            elif status == 'invalid_amount':
                flask.flash('Estimated cost must be a valid non-negative amount.', 'danger')
            else:
                flask.flash('Household purchase updated.', 'success')
            return flask.redirect(flask.url_for('login.expenses'))

        if action == 'create_inventory_item':
            name = (flask.request.form.get('name') or '').strip()
            inventory_level = (flask.request.form.get('inventory_level') or '').strip()
            if not name or not inventory_level:
                flask.flash('Inventory item name and status are required.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            item = repo.create_inventory_item(household.id, user.id, name, inventory_level)
            if not item:
                flask.flash('Choose a valid inventory status.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            flask.flash('Inventory item created.', 'success')
            return flask.redirect(flask.url_for('login.expenses'))

        if action == 'update_inventory_item':
            item_id = flask.request.form.get('item_id', type=int)
            name = (flask.request.form.get('name') or '').strip()
            inventory_level = (flask.request.form.get('inventory_level') or '').strip()
            if not item_id or not name or not inventory_level:
                flask.flash('Inventory item name and status are required.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            _, status = repo.update_inventory_item(household.id, item_id, name, inventory_level)
            if status == 'missing':
                flask.flash('Inventory item not found.', 'danger')
            elif status == 'invalid_level':
                flask.flash('Choose a valid inventory status.', 'danger')
            else:
                flask.flash('Inventory item updated.', 'success')
            return flask.redirect(flask.url_for('login.expenses'))

        if action == 'set_grocery_contribution':
            amount = (flask.request.form.get('amount') or '').strip()
            if not amount:
                flask.flash('Enter a contribution amount.', 'danger')
                return flask.redirect(flask.url_for('login.expenses'))

            _, status = repo.set_grocery_contribution(household.id, user.id, amount)
            if status == 'invalid_amount':
                flask.flash('Contribution must be a valid non-negative amount.', 'danger')
            else:
                flask.flash('Grocery contribution updated.', 'success')
            return flask.redirect(flask.url_for('login.expenses'))

        flask.flash('Unknown expenses action.', 'danger')
        return flask.redirect(flask.url_for('login.expenses'))

    del membership
    return _render(
        'expenses.html',
        user=user,
        household=household,
        **_expenses_context(repo, household, user.id),
    )


@blueprint.route('/ui/expenses/purchases/<int:expense_id>/delete', methods=['POST'])
def delete_purchase(expense_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to track expenses.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    if repo.delete_expense(household.id, expense_id):
        flask.flash('Household purchase deleted.', 'success')
    else:
        flask.flash('Household purchase not found.', 'danger')
    return flask.redirect(flask.url_for('login.expenses'))


@blueprint.route('/ui/expenses/inventory/<int:item_id>/delete', methods=['POST'])
def delete_inventory_item(item_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to track expenses.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    del membership
    if repo.delete_inventory_item(household.id, item_id):
        flask.flash('Inventory item deleted.', 'success')
    else:
        flask.flash('Inventory item not found.', 'danger')
    return flask.redirect(flask.url_for('login.expenses'))


@blueprint.route('/general-anonymous-vote-chatrooms', methods=['GET', 'POST'])
def general_anonymous_vote_chatrooms():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to use chat.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    if flask.request.method == 'POST':
        body = (flask.request.form.get('body') or '').strip()
        reply_to_message_id_raw = (flask.request.form.get('reply_to_message_id') or '').strip()
        if not body:
            flask.flash('Message body is required.', 'danger')
            return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))
        if len(body) > 2000:
            flask.flash('Message body must be 2000 characters or fewer.', 'danger')
            return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))

        reply_to_message_id = None
        if reply_to_message_id_raw:
            try:
                reply_to_message_id = int(reply_to_message_id_raw)
            except ValueError:
                flask.flash('Reply target was invalid.', 'danger')
                return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))

        _, status = repo.create_chat_message(
            household.id,
            user.id,
            body,
            reply_to_message_id=reply_to_message_id,
        )
        if status == 'missing_reply_target':
            flask.flash('The message you tried to reply to was not found.', 'danger')
            return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))

        flask.flash('Message sent.', 'success')
        return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))

    del membership
    messages = repo.get_chat_messages(household.id, limit=50)
    return _render(
        'chat.html',
        user=user,
        household=household,
        messages=_serialize_chat_messages_for_template(repo, household.id, user.id, messages),
        available_reactions=CHAT_REACTION_EMOJIS,
    )


@blueprint.route('/general-anonymous-vote-chatrooms/reactions/<int:message_id>', methods=['POST'])
def toggle_chatroom_reaction(message_id):
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    _, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to use chat.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    _, status = repo.toggle_chat_reaction(
        household.id,
        message_id,
        user.id,
        flask.request.form.get('emoji'),
    )
    if status == 'invalid_emoji':
        flask.flash('That reaction is not supported.', 'danger')
    elif status == 'missing_message':
        flask.flash('That message could not be found.', 'danger')
    elif status == 'added':
        flask.flash('Reaction added.', 'success')
    elif status == 'removed':
        flask.flash('Reaction removed.', 'info')

    return flask.redirect(flask.url_for('login.general_anonymous_vote_chatrooms'))


@blueprint.route('/leaderboard')
def leaderboard():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to see the leaderboard.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    start_raw = flask.request.args.get('start')
    end_raw = flask.request.args.get('end')
    start = None
    end = None

    try:
        if start_raw:
            start_date = datetime.fromisoformat(start_raw).date()
            start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        if end_raw:
            end_date = datetime.fromisoformat(end_raw).date()
            end = datetime.combine(end_date, time.max, tzinfo=timezone.utc)
    except ValueError:
        flask.flash('Start and end must use YYYY-MM-DD format.', 'danger')
        return flask.redirect(flask.url_for('login.leaderboard'))

    del membership
    return _render(
        'leaderboard.html',
        user=user,
        household=household,
        leaderboard=repo.chores_leaderboard(household.id, start=start, end=end),
        start=start_raw or '',
        end=end_raw or '',
    )


@blueprint.route('/ui/events', methods=['GET', 'POST'])
def events():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()
    membership, household, _ = _current_household(repo, user)
    if not household:
        flask.flash('Create or join a household to track events.', 'warning')
        return flask.redirect(flask.url_for('login.no_household'))

    if flask.request.method == 'POST':
        title = (flask.request.form.get('title') or '').strip()
        description = (flask.request.form.get('description') or '').strip() or None
        start_raw = (flask.request.form.get('start_time') or '').strip()
        end_raw = (flask.request.form.get('end_time') or '').strip()

        if not title or not start_raw:
            flask.flash('Event title and start time are required.', 'danger')
            return flask.redirect(flask.url_for('login.events'))

        try:
            start_time = datetime.fromisoformat(start_raw)
            end_time = datetime.fromisoformat(end_raw) if end_raw else None
        except ValueError:
            flask.flash('Use valid date/time values for the event.', 'danger')
            return flask.redirect(flask.url_for('login.events'))

        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if end_time and end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)
        if end_time and end_time < start_time:
            flask.flash('Event end time must be after the start time.', 'danger')
            return flask.redirect(flask.url_for('login.events'))

        repo.create_event(household.id, user.id, title, description, start_time, end_time)
        flask.flash('Event created.', 'success')
        return flask.redirect(flask.url_for('login.events'))

    del membership
    return _render(
        'events.html',
        user=user,
        household=household,
        events=repo.upcoming_events(household.id),
    )


@blueprint.route('/notifications')
def notifications():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    return _render(
        'placeholder.html',
        user=user,
        page_title='Notifications',
        page_description='Notifications are still deferred while the core household features stabilize.',
    )


@blueprint.route('/settings', methods=['GET', 'POST'])
def settings():
    user = _require_logged_in_user()
    if not user:
        return flask.redirect(flask.url_for('login.loginscreen'))

    repo = _get_repo()

    if flask.request.method == 'POST':
        theme_preference = flask.request.form.get('theme_preference')
        updated_user = repo.update_user_theme_preference(user.id, theme_preference)
        if not updated_user:
            flask.flash('Choose a valid appearance setting.', 'danger')
        else:
            flask.flash('Settings saved.', 'success')
        return flask.redirect(flask.url_for('login.settings'))

    return _render(
        'settings.html',
        user=user,
        page_title='Settings',
        theme_preference_options=THEME_PREFERENCE_OPTIONS,
    )


@blueprint.route('/settings/theme', methods=['POST'])
def settings_theme():
    user = _get_logged_in_user()
    if not user:
        return flask.jsonify({'error': 'Authentication required.'}), 401

    payload = flask.request.get_json(silent=True) or {}
    theme_preference = payload.get('theme_preference')
    updated_user = _get_repo().update_user_theme_preference(user.id, theme_preference)
    if not updated_user:
        return flask.jsonify({'error': 'Invalid theme preference.'}), 400

    return flask.jsonify(
        {
            'status': 'ok',
            'data': {
                'theme_preference': updated_user.theme_preference,
            },
        }
    )
