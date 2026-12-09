import flask

from handlers.api_utils import json_error, json_ok, require_household, require_login
from models import HouseholdInvite
from services.repository import Repository


blueprint = flask.Blueprint('households_api', __name__, url_prefix='/households')


@blueprint.route('', methods=['POST'])
@require_login
def create_household():
    payload = flask.request.get_json(silent=True) or {}
    name = (payload.get('name') or '').strip()

    if not name:
        return json_error('Household name is required.', status=400, code='validation_error')

    repo = Repository()
    if repo.get_membership(flask.g.current_user.id):
        return json_error('User is already in a household.', status=409, code='already_in_household')

    household, invite = repo.create_household(flask.g.current_user.id, name)
    return json_ok(
        {
            'household': {'id': household.id, 'name': household.name},
            'invite_code': invite.code,
        },
        status=201,
    )


@blueprint.route('/join', methods=['POST'])
@require_login
def join_household():
    payload = flask.request.get_json(silent=True) or {}
    code = (payload.get('code') or '').strip().upper()
    if not code:
        return json_error('Invite code is required.', status=400, code='validation_error')

    repo = Repository()
    household, status = repo.join_household_by_code(flask.g.current_user.id, code)

    if status == 'invalid_code':
        return json_error('Invalid household invite code.', status=404, code='invalid_code')
    if status == 'expired':
        return json_error('Household invite code has expired.', status=410, code='invite_expired')
    if status == 'already_in_household':
        return json_error('User is already in a household.', status=409, code='already_in_household')

    return json_ok({'household': {'id': household.id, 'name': household.name}})


@blueprint.route('/leave', methods=['POST'])
@require_login
def leave_household():
    repo = Repository()
    household_name, status = repo.leave_household(flask.g.current_user.id)
    if status == 'not_in_household':
        return json_error('User is not in a household.', status=409, code='not_in_household')

    return json_ok({'left_household': household_name})


@blueprint.route('/me', methods=['GET'])
@require_household
def my_household():
    repo = Repository()
    household = repo.get_household_for_user(flask.g.current_user.id)

    active_invite = (
        HouseholdInvite.query.filter_by(household_id=household.id, is_active=True)
        .order_by(HouseholdInvite.created_at.desc())
        .first()
    )

    return json_ok(
        {
            'household': {
                'id': household.id,
                'name': household.name,
                'invite_code': active_invite.code if active_invite else None,
            }
        }
    )


@blueprint.route('/me/members', methods=['GET'])
@require_household
def household_members():
    repo = Repository()
    members = repo.list_household_members(flask.g.household_id)
    return json_ok(
        {
            'members': [
                {
                    'id': member.id,
                    'name': member.name,
                    'username': member.username,
                    'email': member.email,
                }
                for member in members
            ]
        }
    )
