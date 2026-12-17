"""Check every configured project's aggregate counts before publishing to Pages."""
from datetime import datetime
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
STAGES = {n["id"] for n in json.loads((PUBLIC / "generic.json").read_text())["nodes"]}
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


def project_files(projects, scripts, public):
    if not isinstance(projects, list):
        raise ValueError("Expected a list of projects")
    patterns = {
        "id": SLUG,
        "board": r"https://github\.com/(?:users|orgs)/[A-Za-z0-9-]+/projects/[1-9][0-9]*/?",
        "snapshot": rf"snapshot(?:-{SLUG})?\.json",
        "progress": rf"progress(?:-{SLUG})?\.json",
    }
    seen = {("id", "general")}
    for project in projects:
        if not isinstance(project, dict) or set(project) != set(patterns) | {"name"}:
            raise ValueError("Invalid project configuration")
        if not isinstance(project["name"], str) or not project["name"].strip():
            raise ValueError("Missing project name")
        for key, pattern in patterns.items():
            value = project[key]
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError(f"Invalid project {key}")
            if (key, value) in seen:
                raise ValueError(f"Duplicate project {key}")
            seen.add((key, value))
        source = scripts / project["snapshot"]
        target = public / project["progress"]
        if source.is_symlink() or target.is_symlink():
            raise ValueError("Project files may not be symbolic links")
        yield source, target


def export(scripts=HERE, public=PUBLIC):
    projects = json.loads((public / "projects.json").read_text())
    # Check the entire set first so one broken project cannot leave mixed versions.
    snapshots = {target: validate(json.loads(source.read_text()))
                 for source, target in project_files(projects, scripts, public)}
    for target, snapshot in snapshots.items():
        target.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
        count = sum(sum(group.values()) for group in snapshot["counts"].values())
        print(f"{target.name}: {count} tasks")


if __name__ == "__main__":
    export()
