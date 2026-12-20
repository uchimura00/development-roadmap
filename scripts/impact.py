"""Read explicit impact decisions on the downstream Issue. Keep reasons private."""
import hashlib
import json
import re
import subprocess
from collections import defaultdict

from scripts.projects import assignment

RESULTS = {"影響なし": "unaffected", "要修正": "action", "対応済み": "resolved"}
HEADER = re.compile(r"roadmap-impact ([A-Z]\d{2}) ([A-Z]\d{2}) ([a-f0-9]{24}) (影響なし|要修正|対応済み)")


def versions(profile, cards, tasks):
    # The public ordinal can change when an unrelated task moves, so never use it as a version.
    changes = defaultdict(list)
    for card in cards:
        if card["isArchived"] or not assignment(card) or card["type"] != "ISSUE":
            continue
        issue = card["content"]
        if issue["repository"]["nameWithOwner"] != profile["repository"]:
            continue
        key = tasks[assignment(card)["name"]]
        changes[key].append([issue["number"], issue.get("lastEditedAt"), issue.get("closedAt"),
                             (card.get("status") or {}).get("updatedAt"), sorted(issue.get("merges", []))])
    result = {}
    for key, events in changes.items():
        payload = [profile["repository"], profile["id"], key, sorted(events)]
        result[key] = hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:24]
    return result


def comments(repo, number):
    cmd = ["gh", "api", "--paginate", "--slurp", f"repos/{repo}/issues/{number}/comments?per_page=100"]
    pages = json.loads(subprocess.check_output(cmd, stderr=subprocess.PIPE))
    for page in pages:
        yield from page


def writable(repo, login):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", login):
        return False
    cmd = ["gh", "api", f"repos/{repo}/collaborators/{login}/permission", "--jq", ".permission"]
    return subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE).strip() in {"admin", "maintain", "write"}


def decision(comment, target, stamps):
    lines = (comment.get("body") or "").strip().splitlines()
    if len(lines) < 2 or not "".join(lines[1:]).strip():
        return None
    match = HEADER.fullmatch(lines[0])
    if not match:
        return None
    source, task, token, label = match.groups()
    if task != target or source == task or stamps.get(source) != token:
        return None
    return source, RESULTS[label]


def snapshot(profile, cards, tasks):
    repo = profile["repository"]
    stamps = versions(profile, cards, tasks)
    latest, permissions = {}, {}
    for card in cards:
        issue = card.get("content")
        if (card["isArchived"] or card["type"] != "ISSUE" or not assignment(card)
                or issue["repository"]["nameWithOwner"] != repo
                or not (issue.get("comments") or {}).get("totalCount")):
            continue
        target = tasks[assignment(card)["name"]]
        for item in comments(repo, issue["number"]):
            result = decision(item, target, stamps)
            login = (item.get("user") or {}).get("login")
            if not result or not login:
                continue
            if login not in permissions:
                permissions[login] = writable(repo, login)
            if not permissions[login]:
                continue
            source, outcome = result
            # An edit to an older comment must not overrule a more recent decision.
            pair = (target, source)
            if pair not in latest or item["id"] > latest[pair][0]:
                latest[pair] = (item["id"], outcome, issue["number"])
    records = {}
    for (target, source), (_, result, number) in latest.items():
        records.setdefault(target, {})[source] = {"result": result, "issue": number}
    return {"versions": stamps, "impacts": records}


def check(data, stages):
    versions, records = data.get("versions", {}), data.get("impacts", {})
    if (not isinstance(versions, dict) or not isinstance(records, dict)
            or set(versions) - stages or set(records) - versions.keys()
            or any(not isinstance(v, str) or not re.fullmatch(r"[a-f0-9]{24}", v) for v in versions.values())):
        raise ValueError("Invalid impact versions")
    for target, entries in records.items():
        numbers = [i["number"] for i in data["issues"].get(target, [])]
        if not isinstance(entries, dict) or set(entries) - versions.keys() or target in entries:
            raise ValueError("Invalid impact pair")
        for row in entries.values():
            if (not isinstance(row, dict) or set(row) != {"result", "issue"}
                    or row["result"] not in RESULTS.values() or type(row["issue"]) is not int
                    or row["issue"] not in numbers):
                raise ValueError("Invalid impact record")
