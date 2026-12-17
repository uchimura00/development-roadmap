"""Export allowlisted, aggregate task counts. No issue content is queried."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess

OUTPUT = Path(__file__).resolve().parents[1] / "public" / "progress.json"
STATUS = {
    "98236657": "Done",
    "f75ad846": "Backlog",
    "61e4505c": "Ready",
    "47fc9ee4": "In progress",
    "df73e18b": "In review"
}
DELIVERABLES = {
    "fbd41e8a": "raw",
    "e218c6e3": "existing",
    "bb58553e": "goal",
    "a3b5246c": "flow",
    "5be6cc93": "fn",
    "6c2cfdcd": "data",
    "b995f28d": "external",
    "556d0525": "quality",
    "d13ceeeb": "limits",
    "bae75467": "accept",
    "504eef1f": "choice",
    "916ff522": "arch",
    "44943b48": "security",
    "b8d5dcc8": "spec",
    "0ba8f6c6": "state",
    "44c048e0": "erd",
    "a5f92e56": "if",
    "f88611c4": "screens",
    "ff119bbc": "nav",
    "cd6fc07f": "wire",
    "30a765d6": "ui",
    "822c7413": "screen",
    "9fa43dd6": "api",
    "dbfe4d1e": "ops",
    "15b9723d": "logical",
    "191721fe": "db",
    "4b174a05": "module",
    "c34c597d": "proc",
    "969008d9": "auth",
    "5c732a70": "handler",
    "ddacd7e2": "adapter",
    "a580eeb8": "seq",
    "0aa77003": "view",
    "6c2a302d": "monitor",
    "4e3caad6": "plan",
    "942d2f0b": "poc",
    "225864eb": "dev",
    "d8c6c051": "test",
    "561b4e59": "ship"
}
QUERY = """
query($after: String) {
  user(login: "uchimura00") {
    projectV2(number: 5) {
      id
      items(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isArchived
          status: fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { optionId }
          }
          stage: fieldValueByName(name: "成果物") {
            ... on ProjectV2ItemFieldSingleSelectValue { optionId }
          }
        }
      }
    }
  }
}
"""


def pages():
    cursor = None
    while True:
        args = ["gh", "api", "graphql", "-f", "query=" + QUERY]
        if cursor:
            args.extend(["-f", "after=" + cursor])
        data = json.loads(subprocess.check_output(args))
        if data.get("errors"):
            raise RuntimeError("Check Projects read access.")
        project = data["data"]["user"]["projectV2"]
        if not project or project["id"] != "PVT_kwHODLJurs4BsGuE":
            raise RuntimeError("Project unavailable. Check PROJECT_READ_TOKEN.")
        items = project["items"]
        yield from items["nodes"]
        info = items["pageInfo"]
        if not info["hasNextPage"]:
            break
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise RuntimeError("Invalid pagination cursor")
        cursor = info["endCursor"]


def counts(items):
    result = defaultdict(Counter)
    for item in items:
        if not item or item["isArchived"]:
            continue
        stage = DELIVERABLES.get((item["stage"] or {}).get("optionId"))
        if stage:
            status = STATUS.get((item["status"] or {}).get("optionId"), "Unknown")
            result[stage][status] += 1
    if not result:
        raise RuntimeError("Empty export. Previous deployment retained.")
    return dict(result)


if __name__ == "__main__":
    progress = counts(pages())
    print("Tasks:", sum(sum(c.values()) for c in progress.values()))
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": progress
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
