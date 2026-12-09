import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from . import container
from .errors import ConflictError, NotFoundError, ValidationError


def j(s):
    return json.loads(s)


class ServiceTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = container.build(self.root / "db", self.root / "out")
        self.u, self.t, self.b = self.app["users"], self.app["teams"], self.app["boards"]

    def user(self, name="alice"):
        return j(self.u.create_user(json.dumps({"name": name, "display_name": name.title()})))["id"]

    def team(self, admin=None, name="core"):
        admin = admin or self.user()
        return j(self.t.create_team(json.dumps({"name": name, "description": "d", "admin": admin})))["id"], admin

    # users
    def test_user_constraints(self):
        self.user("bob")
        with self.assertRaises(ConflictError):
            self.user("bob")
        with self.assertRaises(ValidationError):
            self.u.create_user(json.dumps({"name": "x" * 65, "display_name": "x"}))
        with self.assertRaises(ValidationError):
            self.u.create_user("not json")

    def test_update_user(self):
        uid = self.user("bob")
        self.u.update_user(json.dumps({"id": uid, "user": {"display_name": "d" * 128}}))
        with self.assertRaises(ValidationError):
            self.u.update_user(json.dumps({"id": uid, "user": {"display_name": "d" * 129}}))
        with self.assertRaises(ValidationError):
            self.u.update_user(json.dumps({"id": uid, "user": {"name": "other"}}))
        with self.assertRaises(NotFoundError):
            self.u.describe_user(json.dumps({"id": "nope"}))

    # teams
    def test_team_membership_and_cap(self):
        tid, admin = self.team()
        users = [self.user(f"u{i}") for i in range(49)]
        self.t.add_users_to_team(json.dumps({"id": tid, "users": users}))  # admin + 49 = 50
        self.t.add_users_to_team(json.dumps({"id": tid, "users": users[:3]}))  # idempotent
        with self.assertRaises(ValidationError):
            self.t.add_users_to_team(json.dumps({"id": tid, "users": [self.user("extra")]}))
        with self.assertRaises(ValidationError):
            self.t.remove_users_from_team(json.dumps({"id": tid, "users": [admin]}))
        self.t.remove_users_from_team(json.dumps({"id": tid, "users": users[:10]}))
        self.assertEqual(len(j(self.t.list_team_users(json.dumps({"id": tid})))), 40)
        self.assertEqual(len(j(self.u.get_user_teams(json.dumps({"id": admin})))), 1)

    def test_team_unique_name_and_update(self):
        tid, admin = self.team(name="a")
        tid2, _ = self.team(admin=self.user("z"), name="b")
        with self.assertRaises(ConflictError):
            self.t.update_team(json.dumps({"id": tid2, "team": {"name": "a"}}))
        self.t.update_team(json.dumps({"id": tid, "team": {"name": "a2"}}))
        self.team(admin=admin, name="a")  # old name is free again
        with self.assertRaises(NotFoundError):
            self.t.create_team(json.dumps({"name": "q", "admin": "ghost"}))

    # boards / tasks
    def test_board_lifecycle_and_export(self):
        tid, admin = self.team()
        bid = j(self.b.create_board(json.dumps({"name": "Sprint 1", "description": "x", "team_id": tid})))["id"]
        with self.assertRaises(ConflictError):
            self.b.create_board(json.dumps({"name": "Sprint 1", "team_id": tid}))
        task = j(self.b.add_task(json.dumps({"board_id": bid, "title": "T1", "user_id": admin})))["id"]
        with self.assertRaises(ConflictError):
            self.b.add_task(json.dumps({"board_id": bid, "title": "T1", "user_id": admin}))
        outsider = self.user("outsider")
        with self.assertRaises(ValidationError):
            self.b.add_task(json.dumps({"board_id": bid, "title": "T2", "user_id": outsider}))
        with self.assertRaises(ConflictError):
            self.b.close_board(json.dumps({"id": bid}))
        with self.assertRaises(ValidationError):
            self.b.update_task_status(json.dumps({"id": task, "status": "DONE"}))
        self.b.update_task_status(json.dumps({"id": task, "status": "IN_PROGRESS"}))
        out = j(self.b.export_board(json.dumps({"id": bid})))["out_file"]
        text = (self.root / "out" / out).read_text()
        self.assertIn("IN PROGRESS (1)", text)
        self.b.update_task_status(json.dumps({"id": task, "status": "COMPLETE"}))
        self.b.close_board(json.dumps({"id": bid}))
        self.assertEqual(j(self.b.list_boards(json.dumps({"id": tid}))), [])
        with self.assertRaises(ConflictError):
            self.b.add_task(json.dumps({"board_id": bid, "title": "T3", "user_id": admin}))
        with self.assertRaises(ConflictError):
            self.b.update_task_status(json.dumps({"id": task, "status": "OPEN"}))

    def test_persistence_across_restart(self):
        tid, _ = self.team()
        other = self.user("n")
        app2 = container.build(self.root / "db", self.root / "out")
        self.assertEqual(len(j(app2["teams"].list_teams())), 1)
        with self.assertRaises(ConflictError):  # indexes rebuilt from disk
            app2["teams"].create_team(json.dumps({"name": "core", "admin": other}))


class HttpTests(SimpleTestCase):
    def test_endpoints_and_error_codes(self):
        with tempfile.TemporaryDirectory() as d, override_settings(DB_DIR=Path(d) / "db", OUT_DIR=Path(d) / "out"):
            container.reset()
            self.addCleanup(container.reset)
            post = lambda url, body: self.client.post("/api/" + url, json.dumps(body), content_type="application/json")
            r = post("users/create", {"name": "a", "display_name": "A"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(post("users/create", {"name": "a", "display_name": "A"}).status_code, 409)
            self.assertEqual(post("users/describe", {"id": "zzz"}).status_code, 404)
            self.assertEqual(post("users/create", {"name": "b"}).status_code, 400)
            self.assertEqual(self.client.get("/api/users/list").status_code, 405)
            self.assertEqual(post("users/list", {}).status_code, 200)
