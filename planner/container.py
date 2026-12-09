"""Wires the services together over one shared Store (lazy singleton)."""
from django.conf import settings

from .boards import BoardService
from .store import Store
from .teams import TeamService
from .users import UserService

_app = None


def build(db_dir, out_dir):
    store = Store(db_dir)
    users = UserService(store)
    teams = TeamService(store, users)
    boards = BoardService(store, teams, users, out_dir)
    return {"users": users, "teams": teams, "boards": boards}


def get_app():
    global _app
    if _app is None:
        _app = build(settings.DB_DIR, settings.OUT_DIR)
    return _app


def reset():
    global _app
    _app = None
