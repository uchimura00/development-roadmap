"""Project the private evaluation onto a small, allow-listed public schema."""
import base64
import json
import re
import subprocess

from scripts.projects import assignment

FLAGS = ("canStart", "canFinalize", "draftAvailable", "confirmed")
BLOCKERS = ("startBlockers", "finalizeBlockers")
CODES = {"applicability", "draft", "own-draft", "condition", "source-applicability",
         "confirmed", "revision", "approval", "build", "criteria", "decision",
         "evidence", "events", "event-open"}


def check_profile(profile):
    if "repository" not in profile:
        if "documents" in profile:
            raise ValueError("Documents require an authorized repository")
        return
    repo = profile["repository"]
    if not isinstance(repo, str) or not re.fullmatch(r"[\w-]+/[\w-][\w.-]*", repo, re.ASCII):
        raise ValueError("Invalid repository")
    paths = profile.get("documents", [])
    if not isinstance(paths, list) or any(
            not isinstance(path, str) or not re.fullmatch(r"(?:[\w-]+/)*[\w-][\w.-]*", path)
            for path in paths):
        raise ValueError("Invalid public document list")


def api(endpoint):
    response = subprocess.run(["gh", "api", endpoint], capture_output=True)
    if response.returncode:
        raise RuntimeError("Project files unavailable. Check PROJECT_READ_TOKEN contents access.")
    return json.loads(response.stdout)


def read_project(repo):
    from automation import validate

    root = "repos/" + repo
    sha = api(root + "/commits/main")["sha"]

    def record(name):
        data = api(f"{root}/contents/.github/roadmap/{name}.json?ref={sha}")
        return json.loads(base64.b64decode(data["content"]), object_pairs_hook=validate.unique_object)

    tree = api(f"{root}/git/trees/{sha}?recursive=1")
    if tree["truncated"]:
        raise RuntimeError("Incomplete document index")
    files = {item["path"] for item in tree["tree"] if item["type"] == "blob"}
    return record("project"), record("state"), files


def summarize(row):
    result = {key: row[key] for key in (*FLAGS, "applicability")}
    for key in BLOCKERS:
        # finalizeBlockers includes all start blockers. Show a shared reason only once.
        pairs = {(item["source"], item["code"]) for item in row[key]}
        if key == "finalizeBlockers":
            pairs -= set(map(tuple, result["startBlockers"]))
        result[key] = [list(pair) for pair in sorted(pairs)]
    return result


def evaluate_records(config, state):
    from automation import evaluate, validate

    data = validate.load_process(validate.PROCESS_DIR)
    return evaluate.evaluate(data, config, state)["nodes"]


def detail_snapshot(profile, cards, tasks):
    config, state, files = read_project(profile["repository"])
    if config["project"] != profile["id"] or config["repository"] != profile["repository"]:
        raise ValueError("Inconsistent project configuration")
    rows = evaluate_records(config, state)
    assessments = {key: summarize(row) for key, row in rows.items()}
    issues = {}
    for card in cards:
        if card["type"] != "ISSUE" or card["isArchived"] or not assignment(card):
            continue
        issue = card["content"]
        if issue["repository"]["nameWithOwner"] != profile["repository"]:
            continue
        key = tasks[assignment(card)["name"]]
        issues.setdefault(key, []).append({"number": issue["number"], "pulls": sorted(issue["pulls"])})
    for group in issues.values():
        group.sort(key=lambda item: item["number"])
    docs = {key: path for key, path in config["documents"].items()
            if path in files and path in profile.get("documents", [])}
    return {"assessments": assessments, "issues": issues, "documents": docs}


def valid_number(value):
    return type(value) is int and 0 < value < 2**53


def check_details(snapshot, profile, stages, documents):
    rows = snapshot["assessments"]
    if not isinstance(rows, dict) or set(rows) != stages:
        raise ValueError("Roadmap and assessment tasks differ")
    for row in rows.values():
        if (set(row) != {*FLAGS, *BLOCKERS, "applicability"}
                or row["applicability"] not in ("applicable", "not-applicable", "undecided")
                or any(type(row[key]) is not bool for key in FLAGS)):
            raise ValueError("Invalid assessment")
        for key in BLOCKERS:
            if not isinstance(row[key], list) or any(
                    not isinstance(pair, list) or len(pair) != 2
                    or pair[0] not in stages or pair[1] not in CODES for pair in row[key]):
                raise ValueError("Invalid public blocker")
    if not isinstance(snapshot["issues"], dict) or set(snapshot["issues"]) - stages:
        raise ValueError("Unexpected linked task")
    for group in snapshot["issues"].values():
        if not isinstance(group, list) or any(
                set(issue) != {"number", "pulls"} or not valid_number(issue["number"])
                or not isinstance(issue["pulls"], list) or not all(map(valid_number, issue["pulls"]))
                for issue in group):
            raise ValueError("Invalid Issue or PR number")
    docs = snapshot["documents"]
    if (not isinstance(docs, dict) or set(docs) - documents
            or set(docs.values()) - set(profile.get("documents", []))):
        raise ValueError("Unexpected document")
