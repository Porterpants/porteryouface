import flask

from handlers.api_utils import json_error, json_ok, require_household
from services.repository import Repository


blueprint = flask.Blueprint('expenses_api', __name__, url_prefix='/expenses')


@blueprint.route('', methods=['POST'])
@require_household
def create_expense():
    payload = flask.request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    description = (payload.get('description') or '').strip() or None
    cost = payload.get('cost')

    if not title:
        return json_error('Expense title is required.', status=400, code='validation_error')
    if cost is None:
        return json_error('Expense cost is required.', status=400, code='validation_error')

    repo = Repository()
    expense = repo.create_expense(flask.g.household_id, flask.g.current_user.id, title, description, cost)
    if not expense:
        return json_error('Expense cost must be a valid decimal number.', status=400, code='validation_error')

    return json_ok(
        {
            'expense': {
                'id': expense.id,
                'title': expense.title,
                'description': expense.description,
                'cost': str(expense.cost),
                'created_by': expense.created_by_user_id,
                'timestamp': expense.created_at.isoformat(),
            }
        },
        status=201,
    )


@blueprint.route('', methods=['GET'])
@require_household
def list_expenses():
    repo = Repository()
    expenses = repo.list_expenses(flask.g.household_id)

    return json_ok(
        {
            'expenses': [
                {
                    'id': expense.id,
                    'title': expense.title,
                    'description': expense.description,
                    'cost': str(expense.cost),
                    'created_by': expense.created_by_user_id,
                    'timestamp': expense.created_at.isoformat(),
                }
                for expense in expenses
            ]
        }
    )
