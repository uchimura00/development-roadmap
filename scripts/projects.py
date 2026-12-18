"""Read configured Projects without retrieving titles, bodies or assignees."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import re
import subprocess

BOARD = r"https://github\.com/(users|orgs)/([a-zA-Z0-9-]+)/projects/([1-9][0-9]*)/?"
QUERY = """
query($owner: String!, $number: Int!, $after: String) {
  owner: OWNER_TYPE(login: $owner) {
    projectV2(number: $number) {
      items(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isArchived
          type
          content { ... on Issue { lastEditedAt closedAt } }
          status: fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name updatedAt }
          }
          task: fieldValueByName(name: "タスク") {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
        }
      }
    }
  }
}
"""


def items(board):
    kind, owner, number = re.fullmatch(BOARD, board).groups()
    query = QUERY.replace("OWNER_TYPE", "user" if kind == "users" else "organization")
    cursor = None
    while True:
        args = ["gh", "api", "graphql", "-f", "query=" + query,
                "-f", "owner=" + owner, "-F", "number=" + number]
        if cursor:
            args.extend(["-f", "after=" + cursor])
        result = subprocess.run(args, capture_output=True)
        if result.returncode:
            raise RuntimeError("Projects query failed. Check PROJECT_READ_TOKEN and repository access.")
        data = json.loads(result.stdout)
        project = ((data.get("data") or {}).get("owner") or {}).get("projectV2")
        if data.get("errors") or not project:
            raise RuntimeError("Project unavailable. Check the board and PROJECT_READ_TOKEN.")
        page = project["items"]
        yield from page["nodes"]
        info = page["pageInfo"]
        if not info["hasNextPage"]:
            return
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise RuntimeError("Invalid pagination cursor")
        cursor = info["endCursor"]


def latest_change(item):
    issue = item.get("content") or {}
    events = (issue.get("lastEditedAt"), issue.get("closedAt"),
              (item["status"] or {}).get("updatedAt"))
    return max((datetime.fromisoformat(s.replace("Z", "+00:00")) for s in events if s),
               default=None)


def aggregate(cards, tasks, statuses, baseline=None):
    counts = defaultdict(Counter)
    latest = {}
    for item in cards:
        if not item or item.get("type") == "REDACTED":
            raise RuntimeError("Project contains inaccessible items. Check private repository access.")
        if item["isArchived"] or not item["task"]:
            continue
        task = tasks.get(item["task"]["name"])
        if not task:
            raise ValueError("Unknown task. Check the タスク options against generic.json.")
        status = (item["status"] or {}).get("name")
        # Keep a single snapshot format for native Issue Status and legacy boards.
        if status == "Todo":
            status = "Ready"
        counts[task][status if status in statuses else "Unknown"] += 1
        stamp = latest_change(item)
        if stamp and (not baseline or stamp >= baseline):
            latest[task] = max(stamp, latest.get(task, stamp))
    if not counts:
        raise RuntimeError("No mapped tasks. Check repository access and the タスク field.")
    # Export relative order only, never private event timestamps.
    ranks = {stamp: i for i, stamp in enumerate(sorted(set(latest.values())), 1)}
    revisions = {task: ranks.get(latest.get(task), 0) for task in tasks.values()}
    return {"counts": dict(counts), "revisions": revisions,
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
