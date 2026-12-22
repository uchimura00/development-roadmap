"""Check every configured project's public data before publishing to Pages."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parent))

from scripts import assessment, impact
from scripts.projects import BOARD, aggregate, items

PUBLIC = HERE.parent / "public"
MODEL = json.loads((PUBLIC / "generic.json").read_text())
TASKS = {n["name"]: n["id"] for n in MODEL["nodes"]}
DOCUMENTS = {g["id"] for g in MODEL["groups"]}
STAGES = set(TASKS.values())
STATUSES = {"Backlog", "Ready", "In progress", "In review", "Done", "Unknown"}
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def validate(data, profile=None):
    fields = {"updated", "counts", "revisions"}
    if profile and "repository" in profile:
        fields.update({"assessments", "issues", "documents", "versions", "impacts"})
        assessment.check_details(data, profile, STAGES, DOCUMENTS)
        impact.check(data, STAGES)
    if not isinstance(data, dict) or set(data) - fields:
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
        if not isinstance(project, dict) or set(project) - (set(patterns) | {"name", "baseline", "repository", "documents"}):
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
        assessment.check_profile(project)
        baseline = None
        if "baseline" in project:
            baseline = datetime.fromisoformat(project["baseline"])
            if baseline.tzinfo is None:
                raise ValueError("Missing baseline timezone")
        target = public / project["progress"]
        if target.is_symlink():
            raise ValueError("Project files may not be symbolic links")
        yield project["board"], baseline, target


def snapshot_for(project, board, baseline):
    cards = list(items(board))
    data = aggregate(cards, TASKS, STATUSES, baseline)
    if "repository" in project:
        data.update(assessment.detail_snapshot(project, cards, TASKS))
        data.update(impact.snapshot(project, cards, TASKS))
    return validate(data, project)


def export(public=PUBLIC):
    projects = json.loads((public / "projects.json").read_text())
    targets = list(project_files(projects, public))
    # Validate the entire catalog before writing. A private read failure is local to one board.
    snapshots = {}
    for project, (board, baseline, path) in zip(projects, targets):
        try:
            snapshots[path] = snapshot_for(project, board, baseline)
        except Exception as exc:
            # Never publish stale data or exception messages containing private fields.
            print(f"::warning::{project['id']} の集計を保留しました ({type(exc).__name__})")
            snapshots[path] = {"unavailable": True}
    if not any("counts" in s for s in snapshots.values()):
        raise RuntimeError("No project could be read. Check project settings and read access.")
    for target, snapshot in snapshots.items():
        target.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
        if "counts" not in snapshot:
            continue
        count = sum(sum(group.values()) for group in snapshot["counts"].values())
        print(f"{target.name}: {count} cards")


def export_in_actions():
    # The existing Pages job runs this script with GH_TOKEN. Do not pass it to pip.
    with TemporaryDirectory() as target:
        subprocess.run([sys.executable, "-I", "-m", "pip", "install", "--only-binary=:all:",
                        "--no-cache-dir", "--target", target, "-r", str(HERE.parent / "process/requirements.txt")],
                       env={"PATH": os.environ["PATH"], "HOME": target}, check=True)
        sys.path.insert(0, target)
        try:
            export()
        finally:
            sys.path.remove(target)


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") == "true":
        export_in_actions()
    else:
        export()
