"""Check every configured project's aggregate counts before publishing to Pages."""
from datetime import datetime
import json
from pathlib import Path
import re

if __package__:
    from .projects import BOARD, aggregate, items
else:
    from projects import BOARD, aggregate, items

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
TASKS = {n["name"]: n["id"] for n in json.loads((PUBLIC / "generic.json").read_text())["nodes"]}
STAGES = set(TASKS.values())
STATUSES = {"Backlog", "Ready", "In progress", "In review", "Done", "Unknown"}
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def validate(data):
    if not isinstance(data, dict) or set(data) - {"updated", "counts", "revisions"}:
        raise ValueError("Invalid snapshot")
    if not isinstance(data.get("counts"), dict) or not data["counts"]:
        raise ValueError("Missing task counts")
    if not isinstance(data.get("updated"), str):
        raise ValueError("Missing update time")
    if datetime.fromisoformat(data["updated"]).tzinfo is None:
        raise ValueError("Missing timezone")
    for key, group in data["counts"].items():
        if key not in STAGES or not isinstance(group, dict) or not group or set(group) - STATUSES:
            raise ValueError("Unexpected stage or status")
        if any(type(n) is not int or n < 1 for n in group.values()):
            raise ValueError("Invalid count")
    revisions = data.get("revisions", {})
    if not isinstance(revisions, dict) or set(revisions) - STAGES:
        raise ValueError("Unexpected revision keys")
    if any(type(n) is not int or not 0 <= n <= len(STAGES) for n in revisions.values()):
        raise ValueError("Invalid revision order")
    return data


def project_files(projects, public):
    if not isinstance(projects, list) or not projects:
        raise ValueError("Expected a list of projects")
    patterns = {"id": SLUG, "board": BOARD, "progress": rf"progress(?:-{SLUG})?\.json"}
    seen = {("id", "general")}
    for project in projects:
        if not isinstance(project, dict) or set(project) - (set(patterns) | {"name", "baseline"}):
            raise ValueError("Invalid project configuration")
        if not isinstance(project.get("name"), str) or not project["name"].strip():
            raise ValueError("Missing project name")
        for key, pattern in patterns.items():
            value = project.get(key)
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError(f"Invalid project {key}")
            entry = (key, value.rstrip("/"))
            if entry in seen:
                raise ValueError(f"Duplicate project {key}")
            seen.add(entry)
        baseline = None
        if "baseline" in project:
            baseline = datetime.fromisoformat(project["baseline"])
            if baseline.tzinfo is None:
                raise ValueError("Missing baseline timezone")
        target = public / project["progress"]
        if target.is_symlink():
            raise ValueError("Project files may not be symbolic links")
        yield project["board"], baseline, target


def export(public=PUBLIC):
    projects = json.loads((public / "projects.json").read_text())
    targets = list(project_files(projects, public))
    # Fail before writing any files if one board is unavailable.
    snapshots = {path: validate(aggregate(items(board), TASKS, STATUSES, baseline))
                 for board, baseline, path in targets}
    for target, snapshot in snapshots.items():
        target.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
        count = sum(sum(group.values()) for group in snapshot["counts"].values())
        print(f"{target.name}: {count} cards")


if __name__ == "__main__":
    export()
