from datetime import datetime, timezone

import flask

from handlers.api_utils import json_error, json_ok, require_household
from services.repository import Repository


blueprint = flask.Blueprint('events_api', __name__, url_prefix='/events')


def _serialize_event(event, include_household_id=False):
    start_time = event.start_time if event.start_time.tzinfo else event.start_time.replace(tzinfo=timezone.utc)
    end_time = None
    if event.end_time:
        end_time = event.end_time if event.end_time.tzinfo else event.end_time.replace(tzinfo=timezone.utc)

    payload = {
        'id': event.id,
        'title': event.title,
        'description': event.description,
        'start_time': start_time.isoformat(),
        'end_time': end_time.isoformat() if end_time else None,
        'created_by': event.created_by_user_id,
        'start': start_time.isoformat(),
        'end': end_time.isoformat() if end_time else None,
        'extendedProps': {
            'description': event.description,
            'created_by': event.created_by_user_id,
        },
    }
    if include_household_id:
        payload['household_id'] = event.household_id
    return payload


def _parse_datetime(value, field_name):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (TypeError, ValueError):
        raise ValueError(f'{field_name} must be an ISO-8601 datetime.')

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _event_payload_from_request():
    payload = flask.request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    description = (payload.get('description') or '').strip() or None
    start_time_raw = payload.get('start_time') or payload.get('start')
    end_time_raw = payload.get('end_time') or payload.get('end')

    if not title:
        return None, json_error('Event title is required.', status=400, code='validation_error')
    if not start_time_raw:
        return None, json_error('start_time is required.', status=400, code='validation_error')

    try:
        start_time = _parse_datetime(start_time_raw, 'start_time')
        end_time = _parse_datetime(end_time_raw, 'end_time') if end_time_raw else None
    except ValueError as exc:
        return None, json_error(str(exc), status=400, code='validation_error')

    if end_time and end_time < start_time:
        return None, json_error('end_time must be after start_time.', status=400, code='validation_error')

    return {
        'title': title,
        'description': description,
        'start_time': start_time,
        'end_time': end_time,
    }, None


@blueprint.route('', methods=['POST'])
@require_household
def create_event():
    event_data, error_response = _event_payload_from_request()
    if error_response:
        return error_response

    repo = Repository()
    event = repo.create_event(
        household_id=flask.g.household_id,
        created_by_user_id=flask.g.current_user.id,
        title=event_data['title'],
        description=event_data['description'],
        start_time=event_data['start_time'],
        end_time=event_data['end_time'],
    )

    return json_ok({'event': _serialize_event(event, include_household_id=True)}, status=201)


@blueprint.route('', methods=['GET'])
@require_household
def list_events():
    start_raw = flask.request.args.get('start')
    end_raw = flask.request.args.get('end')

    try:
        start = _parse_datetime(start_raw, 'start') if start_raw else None
        end = _parse_datetime(end_raw, 'end') if end_raw else None
    except ValueError as exc:
        return json_error(str(exc), status=400, code='validation_error')

    repo = Repository()
    events = repo.list_events(flask.g.household_id, start=start, end=end)
    return json_ok({'events': [_serialize_event(event) for event in events]})


@blueprint.route('/<int:event_id>', methods=['PUT', 'PATCH'])
@require_household
def update_event(event_id):
    event_data, error_response = _event_payload_from_request()
    if error_response:
        return error_response

    repo = Repository()
    event, status = repo.update_event(
        flask.g.household_id,
        event_id,
        event_data['title'],
        event_data['description'],
        event_data['start_time'],
        event_data['end_time'],
    )
    if status == 'missing':
        return json_error('Event was not found.', status=404, code='not_found')

    return json_ok({'event': _serialize_event(event, include_household_id=True)})


@blueprint.route('/<int:event_id>', methods=['DELETE'])
@require_household
def delete_event(event_id):
    repo = Repository()
    status = repo.delete_event(flask.g.household_id, event_id)
    if status == 'missing':
        return json_error('Event was not found.', status=404, code='not_found')

    return json_ok({'deleted_event_id': event_id})


@blueprint.route('/upcoming', methods=['GET'])
@require_household
def upcoming_events():
    repo = Repository()
    events = repo.upcoming_events(flask.g.household_id)

    return json_ok(
        {
            'events': [
                _serialize_event(event)
                for event in events
            ]
        }
    )
