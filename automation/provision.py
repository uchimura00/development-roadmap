"""GitHub operations for a new personal repository and a dedicated Projects board."""
import json
import subprocess
import time

from automation.sync import graphql

COLORS = ["BLUE", "PURPLE", "YELLOW", "ORANGE", "PINK", "GRAY", "GREEN"]
STATUS = {"Backlog": "GREEN", "Todo": "BLUE", "In progress": "YELLOW",
          "In review": "PURPLE", "Done": "ORANGE"}


def api(path, **body):
    args = ["gh", "api", path]
    if body:
        args.extend(["--method", "POST", "--input", "-"])
    return json.loads(subprocess.check_output(args, input=json.dumps(body).encode() if body else None))


def repository(name, existing=None):
    owner, slug = name.split("/")
    if api("user")["login"] != owner:
        raise ValueError("個人アカウントの所有者を確認してください")
    if existing is None:
        repo = api("user/repos", name=slug, private=True, has_issues=True, auto_init=False)
    else:
        repo = api("repos/" + name)
    if (repo["full_name"] != name or not repo["private"] or repo["archived"]
            or (existing is not None and repo["id"] != existing)
            or repo["default_branch"] != "main"):
        raise ValueError("指定した非公開リポジトリと一致しません")
    return repo


def create_board(repo, title):
    result = graphql("""mutation($v:CreateProjectV2Input!){
      createProjectV2(input:$v){projectV2{id number url}}
    }""", v={"ownerId": repo["owner"]["node_id"], "repositoryId": repo["node_id"], "title": title})
    return result["createProjectV2"]["projectV2"]


def board_info(project):
    return graphql("""query($id:ID!){node(id:$id){...on ProjectV2{
        id number url title public owner{...on User{login}}
        repositories(first:10){nodes{nameWithOwner}}
        views(first:20){nodes{id layout name}}
        fields(first:50){nodes{
          ...on ProjectV2SingleSelectField{id name options{id name color description}}
        }}
    }}}""", id=project)["node"]


def configure_board(board, repo, public):
    if board["owner"]["login"] != repo["owner"]["login"]:
        raise ValueError("Projectの所有者が異なります")
    repos = [r["nameWithOwner"] for r in board["repositories"]["nodes"]]
    if repos != [repo["full_name"]]:
        raise ValueError("Projectとリポジトリの対応を確認してください")
    if public and not board["public"]:
        graphql("""mutation($id:ID!){
          updateProjectV2(input:{projectId:$id,public:true}){projectV2{public}}
        }""", id=board["id"])
    elif board["public"] and not public:
        raise ValueError("非公開設定と一致しません")
    views = board["views"]["nodes"]
    if views and not any(v["layout"] == "BOARD_LAYOUT" for v in views):
        graphql("""mutation($id:ID!){
          updateProjectV2View(input:{viewId:$id,name:"カンバン",layout:BOARD_LAYOUT}){projectV2View{id}}
        }""", id=views[0]["id"])
    elif not views:
        graphql("""mutation($id:ID!){
          createProjectV2View(input:{projectId:$id,name:"カンバン",layout:BOARD_LAYOUT}){projectV2View{id}}
        }""", id=board["id"])


def options(pairs):
    return [{"name": name, "description": code, "color": STATUS.get(name, COLORS[i % len(COLORS)])}
            for i, (name, code) in enumerate(pairs)]


def ensure_fields(board, definitions):
    fields = {f["name"]: f for f in board["fields"]["nodes"] if f}
    for name, choices in definitions.items():
        if name not in fields:
            graphql("""mutation($v:CreateProjectV2FieldInput!){
              createProjectV2Field(input:$v){projectV2Field{...on ProjectV2SingleSelectField{id}}}
            }""", v={"projectId": board["id"], "name": name, "dataType": "SINGLE_SELECT",
                     "singleSelectOptions": choices})
            continue
        field = fields[name]
        current = {opt["name"]: opt["id"] for opt in field["options"]}
        if set(current) == {c["name"] for c in choices}:
            continue
        if name != "Status":
            raise ValueError("既存の選択肢が一致しません " + name)
        values = [dict(c, id=current[c["name"]]) if c["name"] in current else c for c in choices]
        graphql("""mutation($v:UpdateProjectV2FieldInput!){
          updateProjectV2Field(input:$v){projectV2Field{...on ProjectV2SingleSelectField{id}}}
        }""", v={"fieldId": field["id"], "singleSelectOptions": values})
    refreshed = board_info(board["id"])
    return {f["name"]: f for f in refreshed["fields"]["nodes"] if f and f["name"] in definitions}


def milestones(repo, names):
    path = f"repos/{repo}/milestones"
    result = {m["title"]: m["number"] for m in api(path + "?per_page=100")}
    for name in names:
        if name not in result:
            result[name] = api(path, title=name)["number"]
    return result


def set_values(project, item, values):
    fields = []
    for i, (field, value) in enumerate(values):
        fields.append(f"""f{i}:updateProjectV2ItemFieldValue(input:{{projectId:$project,itemId:$item,
          fieldId:{json.dumps(field)},value:{{singleSelectOptionId:{json.dumps(value)}}}}}){{
          projectV2Item{{id}}}}""")
    if fields:
        graphql("mutation($project:ID!,$item:ID!){" + " ".join(fields) + "}", project=project, item=item)


def existing_cards(project):
    page = graphql("""query($id:ID!){node(id:$id){...on ProjectV2{
      items(first:100){pageInfo{hasNextPage} nodes{id isArchived content{...on Issue{number}}
        fieldValues(first:30){nodes{...on ProjectV2ItemFieldSingleSelectValue{
          optionId field{...on ProjectV2SingleSelectField{id}}}}}
      }}
    }}}""", id=project)["node"]["items"]
    if page["pageInfo"]["hasNextPage"] or any(not (c.get("content") or {}).get("number")
                                                or c["isArchived"] for c in page["nodes"]):
        raise ValueError("初期構築用のProjectではありません")
    return {item["content"]["number"]: item for item in page["nodes"]}


def add_card(project, issue, current, fields):
    if current:
        item = current["id"]
        values = {v["field"]["id"]: v["optionId"] for v in current["fieldValues"]["nodes"] if v}
    else:
        item = graphql("""mutation($p:ID!,$c:ID!){
           addProjectV2ItemById(input:{projectId:$p,contentId:$c}){item{id}}
        }""", p=project, c=issue["node_id"])["addProjectV2ItemById"]["item"]["id"]
        values = {}
    set_values(project, item, [(key, value) for key, value in fields if key not in values])


def populate(config, plans, milestone_ids):
    repo, project = config["repository"], config["id"]
    cards = existing_cards(project)
    path = f"repos/{repo}/issues"
    existing = api(path + "?state=all&per_page=100")
    by_marker = {i["body"].splitlines()[-1]: i for i in existing if i.get("body")}
    if (len(existing) != len(by_marker) or set(by_marker) - {p["marker"] for p in plans}
            or set(cards) - {i["number"] for i in existing}):
        raise ValueError("初期構築中に別のIssueが追加されています")
    numbers = {}
    for p in plans:
        issue = by_marker.get(p["marker"])
        if not issue:
            issue = api(path, title=p["name"], body=p["body"], milestone=milestone_ids[p["phase"]])
            time.sleep(1)
        add_card(project, issue, cards.get(issue["number"]), p["fields"])
        numbers[p["id"]] = issue["number"]
        print(p["id"], "#" + str(issue["number"]), flush=True)
    return numbers
