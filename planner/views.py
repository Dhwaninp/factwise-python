"""Thin HTTP adapter: POST a JSON body to an endpoint, get the service's JSON back."""
import json

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .container import get_app
from .errors import PlannerError

# endpoint -> (service, method, takes_request)
ROUTES = {
    "users/create": ("users", "create_user", True),
    "users/list": ("users", "list_users", False),
    "users/describe": ("users", "describe_user", True),
    "users/update": ("users", "update_user", True),
    "users/teams": ("users", "get_user_teams", True),
    "teams/create": ("teams", "create_team", True),
    "teams/list": ("teams", "list_teams", False),
    "teams/describe": ("teams", "describe_team", True),
    "teams/update": ("teams", "update_team", True),
    "teams/add_users": ("teams", "add_users_to_team", True),
    "teams/remove_users": ("teams", "remove_users_from_team", True),
    "teams/users": ("teams", "list_team_users", True),
    "boards/create": ("boards", "create_board", True),
    "boards/close": ("boards", "close_board", True),
    "boards/list": ("boards", "list_boards", True),
    "boards/export": ("boards", "export_board", True),
    "tasks/add": ("boards", "add_task", True),
    "tasks/update_status": ("boards", "update_task_status", True),
}


def make_view(service, method, takes_request):
    @csrf_exempt
    @require_http_methods(["POST"])
    def view(request):
        try:
            fn = getattr(get_app()[service], method)
            body = fn(request.body.decode("utf-8") or "{}") if takes_request else fn()
            return HttpResponse(body, content_type="application/json")
        except PlannerError as exc:
            return HttpResponse(json.dumps({"error": str(exc)}), status=exc.status,
                                content_type="application/json")
    return view
