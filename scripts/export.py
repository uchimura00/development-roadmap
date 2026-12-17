"""Validate the aggregate snapshot before publishing it to Pages."""
from datetime import datetime
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
STAGES = {n["id"] for n in json.loads((PUBLIC / "map.json").read_text())["nodes"]}
STATUSES = {"Backlog", "Ready", "In progress", "In review", "Done", "Unknown"}


def validate(data):
    if set(data) - {"updated", "counts", "revisions"} or not data.get("counts"):
        raise ValueError("Invalid snapshot")
    if datetime.fromisoformat(data["updated"]).tzinfo is None:
        raise ValueError("Missing timezone")
    for key, group in data["counts"].items():
        if key not in STAGES or not group or set(group) - STATUSES:
            raise ValueError("Unexpected stage or status")
        if any(type(n) is not int or n < 1 for n in group.values()):
            raise ValueError("Invalid count")
    revisions = data.get("revisions", {})
    if not isinstance(revisions, dict) or set(revisions) - STAGES:
        raise ValueError("Unexpected revision keys")
    if any(type(n) is not int or not 0 <= n <= len(STAGES) for n in revisions.values()):
        raise ValueError("Invalid revision order")
    return data


if __name__ == "__main__":
    snapshot = validate(json.loads((HERE / "snapshot.json").read_text()))
    print("Tasks:", sum(sum(group.values()) for group in snapshot["counts"].values()))
    (PUBLIC / "progress.json").write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
