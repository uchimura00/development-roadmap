"""Synchronize an issue associated with a trusted GitHub event."""
import json
import os
from pathlib import Path
import re
import subprocess


def configure(path):
    """Load the caller's two JSON files before processing its event."""
    global PROJECT, REPO, OWNER, NAME, STATUSES, CONFIG, FIELDS
    settings = json.loads(path.read_text())
    PROJECT = settings["id"]
    REPO = settings["repository"]
    OWNER, NAME = REPO.split("/")
    STATUSES = {name: key for key, name in settings["statuses"].items()}
    CONFIG = json.loads(path.with_name(settings["stagesFile"]).read_text())
    FIELDS = {**settings["fields"], "成果物": CONFIG["groupField"]}
    validate_settings()


def validate_settings():
    # Reject incomplete mappings before making any writes to the caller's board.
    if not {"Status", "タスク", "工程", "成果物"} <= FIELDS.keys() or len(set(FIELDS.values())) < 4:
        raise ValueError("Missing or duplicate project fields")
    if not {"Backlog", "In progress", "In review", "Done"} <= STATUSES.keys() or not (
            {"Todo", "Ready"} & STATUSES.keys()):
        raise ValueError("Missing status mapping")
    options = set()
    for name, (task, phase) in CONFIG["stages"].items():
        if not task or task in options or not CONFIG["groups"].get(name) or not CONFIG["phases"].get(phase):
            raise ValueError("Invalid task mapping")
        options.add(task)
    if not options or CONFIG["groups"].keys() != CONFIG["stages"].keys():
        raise ValueError("Missing task or deliverable")


ISSUE_QUERY = """
query($owner:String!, $name:String!, $number:Int!) {
  repository(owner:$owner,name:$name) {
    issue(number:$number) {
      id body closed stateReason milestone{id} assignees(first:1){totalCount}
      projectItems(first:50,includeArchived:true) {
        nodes { id isArchived project{id}
          task:fieldValueByName(name:"タスク"){...on ProjectV2ItemFieldSingleSelectValue{name}}
          gate:fieldValueByName(name:"工程判定"){...on ProjectV2ItemFieldSingleSelectValue{name}}
          status:fieldValueByName(name:"Status"){
            ...on ProjectV2ItemFieldSingleSelectValue{name}
          }
        }
      }
      closedByPullRequestsReferences(first:50,includeClosedPrs:false) {
        nodes { number state baseRefName isDraft reviewDecision repository{nameWithOwner}
          latestReviews(first:20){nodes{state}}
        }
      }
    }
  }
}"""


def graphql(query, **variables):
    request = json.dumps({"query": query, "variables": variables}).encode()
    response = json.loads(subprocess.check_output(["gh", "api", "graphql", "--input", "-"],
                                                  input=request))
    if response.get("errors"):
        raise RuntimeError("GitHub GraphQL request failed")
    return response["data"]


def repository(query, **variables):
    return graphql(query, owner=OWNER, name=NAME, **variables)["repository"]


def closing_issues(number):
    query = """query($owner:String!, $name:String!, $number:Int!, $after:String){
      repository(owner:$owner,name:$name){
        pullRequest(number:$number){
          closingIssuesReferences(first:100,after:$after){
            nodes{number repository{nameWithOwner}} pageInfo{hasNextPage endCursor}
          }
        }
      }
    }"""
    after = None
    while True:
        pr = repository(query, number=number, after=after)["pullRequest"]
        refs = pr["closingIssuesReferences"]
        for issue in refs["nodes"]:
            if issue["repository"]["nameWithOwner"] == REPO:
                yield issue["number"]
        if not refs["pageInfo"]["hasNextPage"]:
            return
        after = refs["pageInfo"]["endCursor"]


def add_item(issue_id):
    result = graphql("""mutation($project:ID!, $issue:ID!){
      addProjectV2ItemById(input:{projectId:$project,contentId:$issue}){item{id}}
    }""", project=PROJECT, issue=issue_id)
    return result["addProjectV2ItemById"]["item"]["id"]


def set_field(item, name, option):
    graphql("""mutation($project:ID!, $item:ID!, $field:ID!, $option:String!){
      updateProjectV2ItemFieldValue(input:{projectId:$project,itemId:$item,fieldId:$field,
        value:{singleSelectOptionId:$option}}){projectV2Item{id}}
    }""", project=PROJECT, item=item, field=FIELDS[name], option=option)


def task_name(body):
    match = re.search(r"^### タスク\s*\n([^\n]+)", body or "", re.M)
    return match.group(1).strip() if match else None


def classify(issue, item, body):
    name = task_name(body)
    if name not in CONFIG["stages"]:
        return
    task, phase = CONFIG["stages"][name]
    set_field(item, "成果物", CONFIG["groups"][name])
    set_field(item, "工程", CONFIG["phases"][phase])
    # A card starts counting on Pages as soon as its task is assigned.
    set_field(item, "タスク", task)
    if issue["milestone"]:
        return
    result = repository("""query($owner:String!, $name:String!){
      repository(owner:$owner,name:$name){milestones(first:100,states:[OPEN]){nodes{id title}}}
    }""")
    for milestone in result["milestones"]["nodes"]:
        if milestone["title"] == phase:
            graphql("""mutation($id:ID!, $milestone:ID!){
              updateIssue(input:{id:$id,milestoneId:$milestone}){issue{id}}
            }""", id=issue["id"], milestone=milestone["id"])
            return


def reviewable(pr):
    if pr["isDraft"] or pr["reviewDecision"] == "CHANGES_REQUESTED":
        return False
    return not any(r["state"] == "CHANGES_REQUESTED" for r in pr["latestReviews"]["nodes"])


def status(issue, event, current):
    if issue["closed"]:
        return "Done" if issue["stateReason"] == "COMPLETED" else None
    # Moving a Done card to an open column also sends reopened.
    if event["action"] == "reopened" and "pull_request" not in event and "Todo" in STATUSES:
        if current in STATUSES and current != "Done":
            return current
        return None
    linked = [p for p in issue["closedByPullRequestsReferences"]["nodes"]
              if p["state"] == "OPEN" and p["baseRefName"] == "main"
              and p["repository"]["nameWithOwner"] == REPO]
    if linked:
        return "In review" if any(map(reviewable, linked)) else "In progress"
    if "pull_request" in event:
        if event["action"] == "closed" and not event["pull_request"]["merged"]:
            return "In progress"
        return None
    if event["action"] == "reopened":
        return "In progress"
    if issue["assignees"]["totalCount"] and current in (None, "Backlog", "Ready", "Todo"):
        return "In progress"
    return current or "Backlog"


def sync(number, event):
    issue = repository(ISSUE_QUERY, number=number)["issue"]
    card = next((c for c in issue["projectItems"]["nodes"] if c["project"]["id"] == PROJECT), None)
    if card and card["isArchived"]:
        return
    body = issue.get("body", (event.get("issue") or {}).get("body"))
    assigned = card and (card.get("task") or card.get("gate"))
    if not assigned and task_name(body) not in CONFIG["stages"]:
        print(f"::warning::Issue #{number} は未分類です。「タスク」を選択してください。")
        return
    item = card["id"] if card else add_item(issue["id"])
    current = ((card or {}).get("status") or {}).get("name")
    if not assigned:
        classify(issue, item, body)
    if "issue" in event and event["action"] == "edited":
        return
    target = status(issue, event, current)
    if target and current != target:
        set_field(item, "Status", STATUSES[target])
        print(f"Issue #{number} → {target}")


def handle(event):
    if "pull_request" in event:
        pr = event["pull_request"]
        if pr["base"]["ref"] == "main":
            for number in closing_issues(pr["number"]):
                sync(number, event)
    # A corrected form can fill missing fields. Never overwrite manual classifications.
    elif ("issue" in event and event["action"] == "edited"
          and task_name(event["issue"].get("body")) in CONFIG["stages"]):
        sync(event["issue"]["number"], event)
    elif "issue" in event and event["action"] in {"opened", "assigned", "reopened", "closed"}:
        sync(event["issue"]["number"], event)


def main():
    configure(Path(os.environ["ROADMAP_PROJECT"]))
    if os.environ["GITHUB_REPOSITORY"] != REPO:
        raise RuntimeError("Unexpected repository")
    handle(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))


if __name__ == "__main__":
    main()
