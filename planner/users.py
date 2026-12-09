from user_base import UserBase

from .errors import ConflictError, NotFoundError, ValidationError
from .store import new_id, now_iso
from .validation import dumps, parse, text


class UserService(UserBase):
    def __init__(self, store):
        self.store = store
        # name -> id index for O(1) uniqueness checks
        self._by_name = {u["name"]: uid for uid, u in store.table("users").items()}

    # ---- helpers -----------------------------------------------------
    def get(self, user_id) -> dict:
        if not isinstance(user_id, str):
            raise ValidationError("ids must be strings")
        user = self.store.table("users").get(user_id)
        if user is None:
            raise NotFoundError(f"user '{user_id}' not found")
        return user

    # ---- API ---------------------------------------------------------
    def create_user(self, request: str) -> str:
        data = parse(request, ("name", "display_name"))
        name = text(data["name"], "name", 64)
        display = text(data["display_name"], "display_name", 64)
        with self.store.lock:
            if name in self._by_name:
                raise ConflictError(f"user name '{name}' already exists")
            uid = new_id()
            self.store.table("users")[uid] = {
                "id": uid, "name": name, "display_name": display, "creation_time": now_iso()}
            self._by_name[name] = uid
            self.store.save("users")
        return dumps({"id": uid})

    def list_users(self) -> str:
        return dumps([
            {"name": u["name"], "display_name": u["display_name"], "creation_time": u["creation_time"]}
            for u in self.store.table("users").values()])

    def describe_user(self, request: str) -> str:
        user = self.get(parse(request, ("id",))["id"])
        return dumps({
            "id": user["id"], "name": user["name"], "display_name": user["display_name"],
            "description": user["display_name"], "creation_time": user["creation_time"]})

    def update_user(self, request: str) -> str:
        data = parse(request, ("id", "user"))
        changes = parse(data["user"])
        with self.store.lock:
            user = self.get(data["id"])
            if "name" in changes and changes["name"] != user["name"]:
                raise ValidationError("user name cannot be updated")
            if "display_name" in changes:
                user["display_name"] = text(changes["display_name"], "display_name", 128)
            self.store.save("users")
        return dumps({})

    def get_user_teams(self, request: str) -> str:
        uid = self.get(parse(request, ("id",))["id"])["id"]
        return dumps([
            {"name": t["name"], "description": t["description"], "creation_time": t["creation_time"]}
            for t in self.store.table("teams").values() if uid in t["users"]])
