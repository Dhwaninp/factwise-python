import re
from collections import defaultdict
from pathlib import Path

from project_board_base import ProjectBoardBase

from .errors import ConflictError, NotFoundError, ValidationError
from .store import new_id, now_iso
from .validation import dumps, parse, text

STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETE")
BAR_WIDTH = 20


class BoardService(ProjectBoardBase):
    def __init__(self, store, teams, users, out_dir):
        self.store = store
        self.teams = teams
        self.users = users
        self.out_dir = Path(out_dir)
        # in-memory indexes: (team_id, board name) -> board id ; board id -> {title: task id}
        self._board_names = {(b["team_id"], b["name"]): bid for bid, b in store.table("boards").items()}
        self._task_titles = defaultdict(dict)
        for tid, t in store.table("tasks").items():
            self._task_titles[t["board_id"]][t["title"]] = tid

    # ---- helpers -----------------------------------------------------
    def _board(self, board_id):
        if not isinstance(board_id, str):
            raise ValidationError("ids must be strings")
        board = self.store.table("boards").get(board_id)
        if board is None:
            raise NotFoundError(f"board '{board_id}' not found")
        return board

    def _tasks(self, board_id):
        return [self.store.table("tasks")[t] for t in self._task_titles[board_id].values()]

    # ---- API ---------------------------------------------------------
    def create_board(self, request: str):
        data = parse(request, ("name", "team_id"))
        name = text(data["name"], "name", 64)
        desc = text(data.get("description", ""), "description", 128, required=False)
        created = data.get("creation_time")
        if created is not None and not isinstance(created, str):
            raise ValidationError("'creation_time' must be a string")
        with self.store.lock:
            team = self.teams.get(data["team_id"])
            if (team["id"], name) in self._board_names:
                raise ConflictError(f"board '{name}' already exists for this team")
            bid = new_id()
            self.store.table("boards")[bid] = {
                "id": bid, "name": name, "description": desc, "team_id": team["id"],
                "status": "OPEN", "creation_time": created or now_iso(), "end_time": None}
            self._board_names[(team["id"], name)] = bid
            self.store.save("boards")
        return dumps({"id": bid})

    def close_board(self, request: str) -> str:
        data = parse(request, ("id",))
        with self.store.lock:
            board = self._board(data["id"])
            if board["status"] == "CLOSED":
                raise ConflictError("board is already closed")
            pending = [t["title"] for t in self._tasks(board["id"]) if t["status"] != "COMPLETE"]
            if pending:
                raise ConflictError(f"cannot close board; tasks not COMPLETE: {', '.join(pending)}")
            board["status"] = "CLOSED"
            board["end_time"] = now_iso()
            self.store.save("boards")
        return dumps({})

    def add_task(self, request: str) -> str:
        # NOTE: the base docstring has no board reference; "board_id" is required here (see README).
        data = parse(request, ("board_id", "title", "user_id"))
        title = text(data["title"], "title", 64)
        desc = text(data.get("description", ""), "description", 128, required=False)
        created = data.get("creation_time")
        if created is not None and not isinstance(created, str):
            raise ValidationError("'creation_time' must be a string")
        with self.store.lock:
            board = self._board(data["board_id"])
            if board["status"] != "OPEN":
                raise ConflictError("tasks can only be added to an OPEN board")
            user = self.users.get(data["user_id"])
            if user["id"] not in self.teams.get(board["team_id"])["users"]:
                raise ValidationError("task can only be assigned to a member of the board's team")
            if title in self._task_titles[board["id"]]:
                raise ConflictError(f"task '{title}' already exists on this board")
            tid = new_id()
            self.store.table("tasks")[tid] = {
                "id": tid, "board_id": board["id"], "title": title, "description": desc,
                "user_id": user["id"], "status": "OPEN", "creation_time": created or now_iso()}
            self._task_titles[board["id"]][title] = tid
            self.store.save("tasks")
        return dumps({"id": tid})

    def update_task_status(self, request: str):
        data = parse(request, ("id", "status"))
        if not isinstance(data["status"], str) or data["status"] not in STATUSES:
            raise ValidationError(f"'status' must be one of {', '.join(STATUSES)}")
        with self.store.lock:
            if not isinstance(data["id"], str):
                raise ValidationError("ids must be strings")
            task = self.store.table("tasks").get(data["id"])
            if task is None:
                raise NotFoundError(f"task '{data['id']}' not found")
            if self._board(task["board_id"])["status"] == "CLOSED":
                raise ConflictError("cannot change tasks of a CLOSED board")
            task["status"] = data["status"]
            self.store.save("tasks")
        return dumps({})

    def list_boards(self, request: str) -> str:
        team_id = self.teams.get(parse(request, ("id",))["id"])["id"]
        return dumps([{"id": b["id"], "name": b["name"]}
                      for b in self.store.table("boards").values()
                      if b["team_id"] == team_id and b["status"] == "OPEN"])

    def export_board(self, request: str) -> str:
        board = self._board(parse(request, ("id",))["id"])
        team = self.teams.get(board["team_id"])
        tasks = self._tasks(board["id"])
        users = {t["user_id"]: self.users.get(t["user_id"]) for t in tasks}

        w = 64
        done = sum(t["status"] == "COMPLETE" for t in tasks)
        pct = round(100 * done / len(tasks)) if tasks else 0
        filled = BAR_WIDTH * done // len(tasks) if tasks else 0
        lines = ["=" * w, f"  BOARD: {board['name']}".ljust(w - 12) + f"[{board['status']}]".rjust(12), "=" * w,
                 f"  Team        : {team['name']}",
                 f"  Description : {board['description'] or '-'}",
                 f"  Created     : {board['creation_time']}",
                 f"  Ended       : {board['end_time'] or '-'}",
                 f"  Progress    : [{'#' * filled}{'.' * (BAR_WIDTH - filled)}] {pct}% ({done}/{len(tasks)} complete)",
                 ""]
        for status in STATUSES:
            group = [t for t in tasks if t["status"] == status]
            lines += [f"--- {status.replace('_', ' ')} ({len(group)}) " + "-" * (w - 10 - len(status) - len(str(len(group)))), ""]
            for t in sorted(group, key=lambda t: t["creation_time"]):
                u = users[t["user_id"]]
                lines.append(f"  [{'x' if status == 'COMPLETE' else ' '}] {t['title']}")
                if t["description"]:
                    lines.append(f"        {t['description']}")
                lines.append(f"        assignee: {u['display_name']} (@{u['name']})  |  created: {t['creation_time']}")
            if not group:
                lines.append("  (none)")
            lines.append("")
        lines.append("=" * w)

        self.out_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^A-Za-z0-9]+", "_", board["name"]).strip("_") or "board"
        fname = f"board_{slug}_{board['id']}.txt"
        (self.out_dir / fname).write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dumps({"out_file": fname})
