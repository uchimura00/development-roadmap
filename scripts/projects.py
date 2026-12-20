"""Read Project metadata and explicit PR references without fetching Issue text."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import re
import subprocess

BOARD = r"https://github\.com/(users|orgs)/([a-zA-Z0-9-]+)/projects/([1-9][0-9]*)/?"
LINKS = {
    "closing": """closedByPullRequestsReferences(first: 50, includeClosedPrs: true, after: CURSOR) {
        pageInfo { hasNextPage endCursor }
        nodes { id number state mergedAt baseRefName repository { id } }
    }""",
    "mentions": """timelineItems(first: 50, itemTypes: [CROSS_REFERENCED_EVENT], after: CURSOR) {
        pageInfo { hasNextPage endCursor }
        nodes { ... on CrossReferencedEvent {
            source { ... on PullRequest { id number state mergedAt baseRefName repository { id } } }
        } }
    }""",
}
QUERY = """
query($owner: String!, $number: Int!, $after: String) {
  owner: OWNER_TYPE(login: $owner) {
    projectV2(number: $number) {
      items(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isArchived
          type
          content { ... on Issue {
            id number lastEditedAt closedAt comments { totalCount }
            repository { id nameWithOwner defaultBranchRef { name } }
            LINKS
          } }
          status: fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name updatedAt }
          }
          gate: fieldValueByName(name: "工程判定") {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
          task: fieldValueByName(name: "タスク") {
            ... on ProjectV2ItemFieldSingleSelectValue { name }
          }
        }
      }
    }
  }
}
""".replace("LINKS", "\n".join(f"{k}: {v}" for k, v in LINKS.items()).replace("CURSOR", "null"))


def graphql(query, **variables):
    request = json.dumps({"query": query, "variables": variables}).encode()
    result = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=request, capture_output=True)
    if result.returncode:
        raise RuntimeError("PR lookup failed. Check access to linked pull requests.")
    response = json.loads(result.stdout)
    if response.get("errors") or not response.get("data"):
        raise RuntimeError("Incomplete PR lookup")
    return response["data"]


def links(issue, kind):
    page = issue[kind]
    cursor = None
    while True:
        yield from page["nodes"]
        info = page["pageInfo"]
        if not info["hasNextPage"]:
            return
        if not info["endCursor"] or info["endCursor"] == cursor:
            raise RuntimeError("Invalid PR pagination cursor")
        cursor = info["endCursor"]
        query = """query($id: ID!, $cursor: String!) {
          node(id: $id) { ... on Issue { page: CONNECTION } }
        }""".replace("CONNECTION", LINKS[kind].replace("CURSOR", "$cursor"))
        page = graphql(query, id=issue["id"], cursor=cursor)["node"]["page"]


def related_pulls(issue, kind):
    repo = issue["repository"]
    branch = (repo["defaultBranchRef"] or {}).get("name")
    for link in links(issue, kind):
        pr = link if kind == "closing" else (link or {}).get("source")
        if (pr and branch and (pr.get("mergedAt") or pr.get("state") == "OPEN")
                and pr["baseRefName"] == branch
                and pr["repository"]["id"] == repo["id"]):
            yield pr


def explicit_refs(ids):
    # GitHub also emits cross-references for incidental mentions in comments.
    # Read only candidate PR descriptions in memory, retaining just Refs numbers.
    query = "query($ids: [ID!]!) { nodes(ids: $ids) { ... on PullRequest { id body } } }"
    refs = {}
    for start in range(0, len(ids), 50):
        for pr in graphql(query, ids=ids[start:start + 50])["nodes"]:
            if not pr:
                raise RuntimeError("Inaccessible referenced PR")
            lines = re.findall(r"(?im)^[ \t]*refs\b[ \t]*:?[ \t]+(#[0-9]+(?:[ ,\t]+#[0-9]+)*)", pr["body"])
            refs[pr["id"]] = {int(n) for line in lines for n in re.findall(r"#([0-9]+)", line)}
    return refs


def assignment(card):
    if card.get("task") and card.get("gate"):
        raise ValueError("Set either タスク or 工程判定, not both.")
    return card.get("task") or card.get("gate")


def record_pull(issue, pr):
    if pr.get("number"):
        issue["pulls"].add(pr["number"])
    if pr.get("mergedAt"):
        issue["merges"].append(pr["mergedAt"])


def add_merge_times(cards):
    candidates = defaultdict(list)
    for card in cards:
        if not card or card.get("type") != "ISSUE" or card["isArchived"] or not assignment(card):
            continue
        issue = card.get("content")
        if not issue:
            continue
        closing = {pr["id"]: pr for pr in related_pulls(issue, "closing")}
        issue["merges"], issue["pulls"] = [], set()
        for pr in closing.values():
            record_pull(issue, pr)
        for pr in related_pulls(issue, "mentions"):
            if pr["id"] not in closing:
                candidates[pr["id"]].append((issue, pr))
    refs = explicit_refs(list(candidates))
    for pr_id, targets in candidates.items():
        for issue, pr in targets:
            if issue["number"] in refs[pr_id]:
                record_pull(issue, pr)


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
        add_merge_times(page["nodes"])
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
              (item["status"] or {}).get("updatedAt"), *issue.get("merges", []))
    return max((datetime.fromisoformat(s.replace("Z", "+00:00")) for s in events if s),
               default=None)


def aggregate(cards, tasks, statuses, baseline=None):
    counts = defaultdict(Counter)
    latest = {}
    for item in cards:
        if not item or item.get("type") == "REDACTED":
            raise RuntimeError("Project contains inaccessible items. Check private repository access.")
        if item["isArchived"] or not assignment(item):
            continue
        task = tasks.get(assignment(item)["name"])
        if task and task.startswith("G") != bool(item.get("gate")):
            raise ValueError("Task and gate fields are reversed.")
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
