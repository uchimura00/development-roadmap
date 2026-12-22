"""Confirm a reviewed final PR in the caller's private roadmap state."""
import argparse
import base64
from collections import defaultdict
from copy import deepcopy
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from automation import evaluate, validate
from automation.sync import graphql, task_name


STATE = ".github/roadmap/state.json"
PULL = """query($owner:String!, $name:String!, $number:Int!) {
  repository(owner:$owner,name:$name) {
    pullRequest(number:$number) {
      baseRefName body headRefOid mergedAt lastEditedAt reviewDecision mergeCommit{oid}
      closingIssuesReferences(first:100) {
        nodes{number state stateReason repository{nameWithOwner}} pageInfo{hasNextPage}
      }
      reviews(first:100) {
        nodes{author{login} state body submittedAt lastEditedAt commit{oid}}
        pageInfo{hasNextPage}
      }
    }
  }
}"""
SNAPSHOT = """query($owner:String!, $name:String!, $merged:String!) {
  repository(owner:$owner,name:$name) {
    viewerPermission ref(qualifiedName:"refs/heads/main"){target{oid}}
    config:object(expression:"main:.github/roadmap/project.json"){...on Blob{text}}
    state:object(expression:"main:.github/roadmap/state.json"){...on Blob{text}}
    before:object(expression:$merged){...on Blob{text}}
  }
}"""
BOARD = """query($project:ID!, $after:String) {
  node(id:$project){...on ProjectV2 {
    items(first:100,after:$after){
      pageInfo{hasNextPage endCursor}
      nodes{type isArchived
        task:fieldValueByName(name:"タスク"){
          ...on ProjectV2ItemFieldSingleSelectValue{name field{...on ProjectV2SingleSelectField{id}}}
        }
        gate:fieldValueByName(name:"工程判定"){...on ProjectV2ItemFieldSingleSelectValue{name}}
        content{...on Issue{number body state stateReason repository{nameWithOwner}}}
      }
    }
  }}
}"""
COMMIT = """mutation($input:CreateCommitOnBranchInput!){
  createCommitOnBranch(input:$input){commit{oid}}
}"""


def repository(repo, query, **variables):
    owner, name = repo.split("/")
    return graphql(query, owner=owner, name=name, **variables)["repository"]


def can_write(repo, login):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", login):
        return False
    permission = subprocess.check_output(
        ["gh", "api", f"repos/{repo}/collaborators/{login}/permission", "--jq", ".permission"],
        text=True)
    return permission.strip() in {"admin", "maintain", "write"}


def completed(issue):
    return issue["state"] == "CLOSED" and issue["stateReason"] == "COMPLETED"


def reviewed(repo, pr):
    """Require an explicit attestation on the merged head, bound to both task and Issue."""
    merged = pr["mergedAt"]
    if (not merged or not pr["mergeCommit"] or pr["baseRefName"] != "main"
            or (pr["lastEditedAt"] or "") > merged
            or pr["reviewDecision"] in ("CHANGES_REQUESTED", "REVIEW_REQUIRED")):
        return set()
    if any(pr[key]["pageInfo"]["hasNextPage"] for key in ("closingIssuesReferences", "reviews")):
        raise ValueError("Issue またはレビューが100件を超えたため手動確認が必要です")
    closing = {int(n) for n in re.findall(r"(?im)^Closes #([1-9][0-9]*)[ \t]*\r?$", pr["body"])}
    linked = {i["number"] for i in pr["closingIssuesReferences"]["nodes"]
              if i["repository"]["nameWithOwner"] == repo and completed(i)}
    targets = closing & linked
    if not targets:
        return set()

    latest = {}
    for review in pr["reviews"]["nodes"]:
        if review["author"] and review["submittedAt"] and review["submittedAt"] <= merged:
            latest[review["author"]["login"]] = review
    result = set()
    for login, review in latest.items():
        if review["state"] == "CHANGES_REQUESTED" and can_write(repo, login):
            return set()
        if (review["state"] not in ("APPROVED", "COMMENTED")
                or (review["commit"] or {}).get("oid") != pr["headRefOid"]
                or (review["lastEditedAt"] or "") > merged):
            continue
        markers = set()
        for line in review["body"].splitlines():
            match = re.fullmatch(r"完了条件確認済み ([PRBSITLM][0-9]{2}) #([1-9][0-9]*)", line.strip())
            if not match:
                break
            if int(match[2]) in targets:
                markers.add((match[1], int(match[2])))
        if markers and can_write(repo, login):
            result.update(markers)
    return result


def board_items(project):
    after = None
    while True:
        items = graphql(BOARD, project=project, after=after)["node"]["items"]
        yield from items["nodes"]
        if not items["pageInfo"]["hasNextPage"]:
            break
        after = items["pageInfo"]["endCursor"]


def task_issues(data, config, items):
    names = {t["name"]: t["id"] for t in data["tasks"]}
    groups = defaultdict(dict)
    for item in items:
        if item["isArchived"] or item["type"] in ("DRAFT_ISSUE", "PULL_REQUEST"):
            continue
        issue = item["content"]
        if item["type"] != "ISSUE" or not issue:
            raise ValueError("Project に読み取れない項目があります")
        if issue["repository"]["nameWithOwner"] != config["repository"]:
            continue
        task = item["task"]
        if not task and item["gate"]:
            continue
        if not task:
            number = issue["number"]
            print(f"::warning::Issue #{number} のタスク分類を確認してください")
            # A known sibling with missing fields blocks its own task only.
            expected = names.get(task_name(issue.get("body")))
            if expected:
                groups[expected][number] = False
            continue
        if (not task or task["field"]["id"] != config["fields"]["タスク"]
                or task["name"] not in names or item["gate"]):
            raise ValueError(f'Issue #{issue["number"]} のタスク分類を確認してください')
        groups[names[task["name"]]][issue["number"]] = completed(issue)
    return groups


def proposed(data, config, current, before, revision, targets, groups):
    """Evaluate the whole task, including every requirement, without inventing approvals."""
    result = deepcopy(current)
    pending = set()
    for task, number in sorted(targets):
        issues = groups.get(task, {})
        record = current["nodes"].get(task)
        if record and record.get("revision") == revision and record["state"] == "confirmed":
            print(f"{task} 反映済み")
        elif not issues.get(number) or not all(issues.values()):
            print(f"{task} #{number} 保留　Project の対応または関連Issueの完了を確認してください")
        elif record != before["nodes"].get(task):
            print(f"{task} 保留　マージ後に判定記録が更新されています")
        elif any(task in r.get("nodes", {}) for r in current.get("requirements", {}).values()):
            print(f"{task} 保留　要求ごとの判定記録を個別に確認してください")
        else:
            pending.add(task)

    # When a PR closes dependent tasks together, accept prerequisites first.
    while pending:
        accepted = set()
        for task in sorted(pending):
            candidate = deepcopy(result)
            candidate["nodes"].setdefault(task, {}).update(
                state="confirmed", criteriaMet=True, revision=revision)
            row = evaluate.evaluate(data, config, candidate)["nodes"][task]
            if row["applicability"] == "applicable" and row["confirmed"]:
                result = candidate
                accepted.add(task)
        if not accepted:
            for task in sorted(pending):
                print(f"{task} 保留　適用範囲・着手条件・確定条件の確認が必要です")
            break
        pending -= accepted
    return result


def snapshot(repo, revision):
    obj = repository(repo, SNAPSHOT, merged=f"{revision}:{STATE}")
    def read(key):
        return json.loads(obj[key]["text"], object_pairs_hook=validate.unique_object,
                          parse_constant=validate.invalid_number)
    if obj["viewerPermission"] not in ("ADMIN", "MAINTAIN", "WRITE"):
        raise PermissionError("判定記録への書き込み権限を確認してください")
    config = read("config")
    if config["repository"] != repo:
        raise ValueError("案件設定のリポジトリが一致しません")
    return obj["ref"]["target"]["oid"], config, read("state"), read("before")


def commit(repo, head, number, state, tasks):
    content = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    # Match the compact draft rows used in state files to keep review diffs small.
    content = re.sub(r'\{\n +\"state\": \"draft\"\n +\}', '{ "state": "draft" }', content)
    request = {
        "branch": {"repositoryNameWithOwner": repo, "branchName": "main"},
        "expectedHeadOid": head,
        "message": {"headline": f"chore: PR #{number} の完了確認を反映する ({', '.join(tasks)})"},
        "fileChanges": {"additions": [
            {"path": STATE, "contents": base64.b64encode(content.encode()).decode()}
        ]},
    }
    return graphql(COMMIT, input=request)["createCommitOnBranch"]["commit"]["oid"]


def check_project(repo, data):
    _, config, state, _ = snapshot(repo, "main")
    groups = task_issues(data, config, board_items(config["id"]))
    result = evaluate.evaluate(data, config, state)
    count = sum(row["confirmed"] for row in result["nodes"].values())
    print(f"事前確認（書き込みなし）　Project のタスク {len(groups)} 件、確定済み {count} 件")


def run(repo, number, apply=False):
    data = validate.load_process(validate.PROCESS_DIR)
    if number is None:
        if apply:
            raise ValueError("反映にはマージ済みPR番号が必要です")
        return check_project(repo, data)
    for attempt in range(3):
        pr = repository(repo, PULL, number=number)["pullRequest"]
        targets = reviewed(repo, pr)
        if apply and attempt < 2 and any(i["state"] == "OPEN" and i["repository"]["nameWithOwner"] == repo
                                         for i in pr["closingIssuesReferences"]["nodes"]):
            # Issue closure and the PR's closed event may be delivered in either order.
            time.sleep(3)
            continue
        if not targets:
            if not apply:
                check_project(repo, data)
            print(f"PR #{number} 対象外　最終版の完了確認と完了した Closes 対象が揃っていません")
            return
        revision = pr["mergeCommit"]["oid"]
        head, config, state, before = snapshot(repo, revision)
        groups = task_issues(data, config, board_items(config["id"]))
        updated = proposed(data, config, state, before, revision, targets, groups)
        if updated == state:
            print("判定記録の変更なし")
            return
        tasks = sorted(t for t, v in updated["nodes"].items() if v != state["nodes"].get(t))
        if not apply:
            print("確定可能（書き込みなし）", *tasks)
            return
        try:
            oid = commit(repo, head, number, updated, tasks)
        except subprocess.CalledProcessError:
            # Another merge may have won the race. Never force or reuse stale state.
            if attempt == 2 or snapshot(repo, revision)[0] == head:
                raise
            time.sleep(1)
            continue
        print("確定済み", *tasks, oid)
        return oid


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    pr = os.environ["PR_NUMBER"].strip()
    updated = run(os.environ["GITHUB_REPOSITORY"], int(pr) if pr else None, args.apply)
    if updated and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write("changed=true\n")
