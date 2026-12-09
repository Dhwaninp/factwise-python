

---

## Solution Summary

A Django project (`config/`) with one app (`planner/`) that implements `UserBase`, `TeamBase` and
`ProjectBoardBase` as `UserService`, `TeamService` and `BoardService`. Each API takes and returns JSON strings,
exactly as in the base-class docstrings. The services are also exposed over HTTP (`POST /api/<endpoint>`,
see `planner/views.py`).

```
pip install -r requirements.txt
python manage.py test          # unit + HTTP tests
python manage.py runserver     # e.g. POST /api/users/create  {"name": "a", "display_name": "A"}
```

### Design choices
* **Layering**: services hold the logic; `views.py` is a thin adapter that maps errors to HTTP codes
  (400 validation, 404 not found, 409 conflict). Services can be used directly without Django.
* **Persistence**: one JSON file per collection in `db/` (users, teams, boards, tasks). Data is loaded into memory
  at start-up, along with name indexes, so lookups and uniqueness checks are O(1). Every change is written through
  atomically (temp file + `os.replace`) under a lock, so a crash can't corrupt a file. I used no Django ORM or SQL
  database because the brief asks for local file storage.
* **Errors**: `ValidationError`, `NotFoundError`, `ConflictError` (`planner/errors.py`). Bad JSON, missing or
  mistyped fields, over-length values and unknown ids are all rejected. Multi-user operations validate everything
  before changing anything, so they succeed or fail as a whole.
* **Export**: `export_board` writes `out/board_<name>_<id>.txt`, with a header, a progress bar and tasks grouped by
  status with assignee and timestamps.

### Assumptions
* `add_task` has no board reference in its docstring, so the request also needs **`board_id`**.
* A task can only be assigned to a member of the board's team.
* The team admin must be an existing user and is automatically a team member. The admin can't be removed from the
  team until another admin is set.
* The 50-user cap applies to a request's list and to the total team size. Adding an existing member is a no-op.
* Length limits follow each method's docstring (e.g. display name: 64 on create, 128 on update).
* `describe_user` has a `description` field in its spec; it returns the display name there.
* Updates accept partial payloads. Methods with no documented return value return `{}`.
* A board can be closed once; closed boards accept no new tasks or status changes. An empty board can be closed.
  `list_boards` returns only OPEN boards. Task status may move freely between any of the three states.
* `creation_time` may be supplied for boards and tasks, otherwise it's set to the current UTC time.
* Ids are short random hex strings. There is no authentication, since the brief doesn't mention it.
