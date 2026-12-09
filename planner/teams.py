from team_base import TeamBase

from .errors import ConflictError, NotFoundError, ValidationError
from .store import new_id, now_iso
from .validation import dumps, parse, text

MAX_TEAM_USERS = 50


class TeamService(TeamBase):
    def __init__(self, store, users):
        self.store = store
        self.users = users
        self._by_name = {t["name"]: tid for tid, t in store.table("teams").items()}

    def get(self, team_id) -> dict:
        if not isinstance(team_id, str):
            raise ValidationError("ids must be strings")
        team = self.store.table("teams").get(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")
        return team

    def _user_ids(self, data) -> list:
        """Validated, de-duplicated list of existing user ids from a request."""
        ids = data["users"]
        if not isinstance(ids, list) or not ids:
            raise ValidationError("'users' must be a non-empty list")
        if len(ids) > MAX_TEAM_USERS:
            raise ValidationError(f"at most {MAX_TEAM_USERS} users per request")
        if not all(isinstance(u, str) for u in ids):
            raise ValidationError("user ids must be strings")
        ids = list(dict.fromkeys(ids))
        for uid in ids:
            self.users.get(uid)  # raises NotFoundError (also for non-string ids)
        return ids

    @staticmethod
    def _view(t):
        return {"name": t["name"], "description": t["description"],
                "creation_time": t["creation_time"], "admin": t["admin"]}

    def create_team(self, request: str) -> str:
        data = parse(request, ("name", "admin"))
        name = text(data["name"], "name", 64)
        desc = text(data.get("description", ""), "description", 128, required=False)
        with self.store.lock:
            admin = self.users.get(data["admin"])["id"]
            if name in self._by_name:
                raise ConflictError(f"team name '{name}' already exists")
            tid = new_id()
            self.store.table("teams")[tid] = {
                "id": tid, "name": name, "description": desc, "admin": admin,
                "users": [admin], "creation_time": now_iso()}  # admin is a member
            self._by_name[name] = tid
            self.store.save("teams")
        return dumps({"id": tid})

    def list_teams(self) -> str:
        return dumps([self._view(t) for t in self.store.table("teams").values()])

    def describe_team(self, request: str) -> str:
        return dumps(self._view(self.get(parse(request, ("id",))["id"])))

    def update_team(self, request: str) -> str:
        data = parse(request, ("id", "team"))
        changes = parse(data["team"])
        with self.store.lock:
            team = self.get(data["id"])
            new_name = team["name"]
            if "name" in changes:
                new_name = text(changes["name"], "name", 64)
                if new_name != team["name"] and new_name in self._by_name:
                    raise ConflictError(f"team name '{new_name}' already exists")
            if "description" in changes:
                team["description"] = text(changes["description"], "description", 128, required=False)
            if "admin" in changes:
                admin = self.users.get(changes["admin"])["id"]
                team["admin"] = admin
                if admin not in team["users"]:
                    if len(team["users"]) >= MAX_TEAM_USERS:
                        raise ValidationError(f"team already has {MAX_TEAM_USERS} users")
                    team["users"].append(admin)
            if new_name != team["name"]:
                del self._by_name[team["name"]]
                self._by_name[new_name] = team["id"]
                team["name"] = new_name
            self.store.save("teams")
        return dumps({})

    def add_users_to_team(self, request: str):
        data = parse(request, ("id", "users"))
        with self.store.lock:
            team = self.get(data["id"])
            ids = self._user_ids(data)
            members = team["users"]
            new = [u for u in ids if u not in members]
            if len(members) + len(new) > MAX_TEAM_USERS:
                raise ValidationError(f"a team can have at most {MAX_TEAM_USERS} users")
            members.extend(new)
            self.store.save("teams")
        return dumps({})

    def remove_users_from_team(self, request: str):
        data = parse(request, ("id", "users"))
        with self.store.lock:
            team = self.get(data["id"])
            ids = self._user_ids(data)
            if team["admin"] in ids:
                raise ValidationError("the team admin cannot be removed; change the admin first")
            team["users"] = [u for u in team["users"] if u not in set(ids)]
            self.store.save("teams")
        return dumps({})

    def list_team_users(self, request: str):
        team = self.get(parse(request, ("id",))["id"])
        out = []
        for uid in team["users"]:
            u = self.users.get(uid)
            out.append({"id": uid, "name": u["name"], "display_name": u["display_name"]})
        return dumps(out)
