from datetime import datetime, time, timezone

import flask

from handlers.api_utils import json_error, json_ok, require_household
from services.repository import Repository


blueprint = flask.Blueprint('chores_api', __name__, url_prefix='/chores')


@blueprint.route('', methods=['POST'])
@require_household
def create_chore():
    payload = flask.request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    description = (payload.get('description') or '').strip() or None
    assigned_to_user_id = payload.get('assigned_to_user_id')
    priority = (payload.get('priority') or 'medium').strip().lower()
    due_date_raw = (payload.get('due_date') or '').strip()

    if not title:
        return json_error('Chore title is required.', status=400, code='validation_error')
    if priority not in {'low', 'medium', 'high'}:
        return json_error('Priority must be low, medium, or high.', status=400, code='validation_error')

    if assigned_to_user_id in ('', None):
        assigned_to_user_id = None
    else:
        try:
            assigned_to_user_id = int(assigned_to_user_id)
        except (TypeError, ValueError):
            return json_error('Assigned roommate is invalid.', status=400, code='validation_error')

    due_date = None
    if due_date_raw:
        try:
            due_date = datetime.fromisoformat(due_date_raw).date()
        except ValueError:
            return json_error('Due date must be ISO format YYYY-MM-DD.', status=400, code='validation_error')

    repo = Repository()
    assignee = repo.get_household_member_user(flask.g.household_id, assigned_to_user_id)
    if assigned_to_user_id is not None and not assignee:
        return json_error('Assigned roommate must belong to your household.', status=400, code='validation_error')

    chore = repo.create_chore(
        flask.g.household_id,
        flask.g.current_user.id,
        title,
        description,
        assigned_to_user_id=assigned_to_user_id,
        priority=priority,
        due_date=due_date,
    )

    return json_ok(
        {
            'chore': {
                'id': chore.id,
                'title': chore.title,
                'description': chore.description,
                'status': chore.status,
                'household_id': chore.household_id,
                'priority': chore.priority,
                'due_date': chore.due_date.isoformat() if chore.due_date else None,
                'assigned_to_user_id': chore.assigned_to_user_id,
                'assigned_to': (
                    {
                        'id': assignee.id,
                        'name': assignee.name,
                        'username': assignee.username,
                    }
                    if assignee
                    else None
                ),
                'created_at': chore.created_at.isoformat(),
            }
        },
        status=201,
    )


@blueprint.route('', methods=['GET'])
@require_household
def list_chores():
    status = (flask.request.args.get('status') or '').strip() or None
    scope = (flask.request.args.get('scope') or 'all').strip().lower()
    filter_by = (flask.request.args.get('filter') or 'all').strip().lower()
    sort_by = (flask.request.args.get('sort') or 'created').strip().lower()
    if scope not in {'all', 'personal', 'household'}:
        return json_error('scope must be all, personal, or household.', status=400, code='validation_error')
    if filter_by not in {'all', 'overdue', 'due_today', 'completed', 'mine'}:
        return json_error('filter must be all, overdue, due_today, completed, or mine.', status=400, code='validation_error')
    if sort_by not in {'created', 'due_date', 'priority', 'assigned_user'}:
        return json_error('sort must be created, due_date, priority, or assigned_user.', status=400, code='validation_error')

    repo = Repository()
    members = repo.list_household_members(flask.g.household_id)
    members_by_id = {member.id: member for member in members}
    chores = repo.list_chores(
        flask.g.household_id,
        status='completed' if filter_by == 'completed' else status,
        assigned_to_user_id=flask.g.current_user.id if scope == 'personal' else None,
        unassigned_only=scope == 'household',
    )
    today = datetime.now(timezone.utc).date()
    if filter_by == 'overdue':
        chores = [chore for chore in chores if chore.status != 'completed' and chore.due_date and chore.due_date < today]
    elif filter_by == 'due_today':
        chores = [chore for chore in chores if chore.due_date == today]
    elif filter_by == 'mine':
        chores = [chore for chore in chores if chore.assigned_to_user_id == flask.g.current_user.id]

    priority_order = {'high': 0, 'medium': 1, 'low': 2}
    if sort_by == 'due_date':
        chores = sorted(chores, key=lambda chore: (chore.due_date is None, chore.due_date or today, chore.created_at), reverse=False)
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

    return json_ok(
        {
            'chores': [
                {
                    'id': chore.id,
                    'title': chore.title,
                    'description': chore.description,
                    'status': chore.status,
                    'priority': chore.priority,
                    'due_date': chore.due_date.isoformat() if chore.due_date else None,
                    'assigned_to_user_id': chore.assigned_to_user_id,
                    'assigned_to': (
                        {
                            'id': members_by_id[chore.assigned_to_user_id].id,
                            'name': members_by_id[chore.assigned_to_user_id].name,
                            'username': members_by_id[chore.assigned_to_user_id].username,
                        }
                        if chore.assigned_to_user_id and chore.assigned_to_user_id in members_by_id
                        else None
                    ),
                    'created_at': chore.created_at.isoformat(),
                    'completed_at': chore.completed_at.isoformat() if chore.completed_at else None,
                }
                for chore in chores
            ]
        }
    )


@blueprint.route('/<int:chore_id>/complete', methods=['POST'])
@require_household
def complete_chore(chore_id):
    repo = Repository()
    completion, status = repo.complete_chore(flask.g.household_id, chore_id, flask.g.current_user.id)

    if status == 'missing':
        return json_error('Chore not found.', status=404, code='not_found')
    if status == 'already_completed':
        return json_error('Chore is already completed.', status=409, code='already_completed')

    return json_ok(
        {
            'completion': {
                'id': completion.id,
                'chore_id': completion.chore_id,
                'user_id': completion.user_id,
                'completed_at': completion.completed_at.isoformat(),
            }
        }
    )


@blueprint.route('/<int:chore_id>', methods=['PATCH'])
@require_household
def update_chore(chore_id):
    payload = flask.request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    description = (payload.get('description') or '').strip() or None
    assigned_to_user_id = payload.get('assigned_to_user_id')
    priority = (payload.get('priority') or 'medium').strip().lower()
    due_date_raw = (payload.get('due_date') or '').strip()

    repo = Repository()
    if priority not in {'low', 'medium', 'high'}:
        return json_error('Priority must be low, medium, or high.', status=400, code='validation_error')
    if assigned_to_user_id in ('', None):
        assigned_to_user_id = None
    else:
        try:
            assigned_to_user_id = int(assigned_to_user_id)
        except (TypeError, ValueError):
            return json_error('Assigned roommate is invalid.', status=400, code='validation_error')

        if not repo.get_household_member_user(flask.g.household_id, assigned_to_user_id):
            return json_error('Assigned roommate must belong to your household.', status=400, code='validation_error')

    due_date = None
    if due_date_raw:
        try:
            due_date = datetime.fromisoformat(due_date_raw).date()
        except ValueError:
            return json_error('Due date must be ISO format YYYY-MM-DD.', status=400, code='validation_error')

    chore = repo.get_chore(flask.g.household_id, chore_id)
    if not chore:
        return json_error('Chore not found.', status=404, code='not_found')

    if any(key in payload for key in ('title', 'description', 'priority', 'due_date')):
        if 'title' in payload and not title:
            return json_error('Chore title is required.', status=400, code='validation_error')
        if 'title' in payload:
            chore.title = title
        if 'description' in payload:
            chore.description = description
        if 'priority' in payload:
            chore.priority = priority
        if 'due_date' in payload:
            chore.due_date = due_date

    if 'assigned_to_user_id' in payload:
        chore.assigned_to_user_id = assigned_to_user_id

    repo.session.commit()
    assignee = repo.get_household_member_user(flask.g.household_id, chore.assigned_to_user_id)

    return json_ok(
        {
            'chore': {
                'id': chore.id,
                'title': chore.title,
                'description': chore.description,
                'status': chore.status,
                'priority': chore.priority,
                'due_date': chore.due_date.isoformat() if chore.due_date else None,
                'assigned_to_user_id': chore.assigned_to_user_id,
                'assigned_to': (
                    {
                        'id': assignee.id,
                        'name': assignee.name,
                        'username': assignee.username,
                    }
                    if assignee
                    else None
                ),
                'created_at': chore.created_at.isoformat(),
                'completed_at': chore.completed_at.isoformat() if chore.completed_at else None,
            }
        }
    )


@blueprint.route('/<int:chore_id>', methods=['DELETE'])
@require_household
def delete_chore(chore_id):
    repo = Repository()
    status = repo.delete_chore(flask.g.household_id, chore_id)
    if status == 'missing':
        return json_error('Chore not found.', status=404, code='not_found')
    return json_ok({'deleted': True})


@blueprint.route('/leaderboard', methods=['GET'])
@require_household
def leaderboard():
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
        return json_error('start/end must be ISO dates (YYYY-MM-DD).', status=400, code='validation_error')

    repo = Repository()
    rows = repo.chores_leaderboard(flask.g.household_id, start=start, end=end)

    return json_ok(
        {
            'leaderboard': [
                {
                    'user_id': row.user_id,
                    'username': row.username,
                    'name': row.name,
                    'completed_chores': int(row.completed_count),
                }
                for row in rows
            ]
        }
    )
