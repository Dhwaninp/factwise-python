"""Tiny JSON-file persistence layer.

Each collection (users, teams, boards, tasks) is one JSON file in ``db/`` holding
``{id: record}``. Collections are loaded once into memory, so reads are O(1) by id,
and every mutation is written through atomically (temp file + ``os.replace``) so a
crash can never leave a half-written file. A single re-entrant lock serialises writers.
"""
import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Store:
    COLLECTIONS = ("users", "teams", "boards", "tasks")

    def __init__(self, db_dir):
        self.dir = Path(db_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._data = {name: self._load(name) for name in self.COLLECTIONS}

    def _path(self, name):
        return self.dir / f"{name}.json"

    def _load(self, name):
        try:
            with open(self._path(name), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def table(self, name) -> dict:
        """Live in-memory view. Call ``save`` after mutating it."""
        return self._data[name]

    def save(self, name):
        fd, tmp = tempfile.mkstemp(dir=self.dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._data[name], f, indent=2)
            os.replace(tmp, self._path(name))
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
