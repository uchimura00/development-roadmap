"""Set up one new repository with no imported decisions or completed tasks."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from automation import evaluate, provision as gh, validate
from scripts.build_roadmap import build


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != text:
        raise ValueError(f"既存ファイルを上書きできません {path}")
    path.write_text(text)


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def groups(model):
    docs = {d["id"]: d["name"] for d in model["groups"]}
    return {n["id"]: "・".join(docs[k] for k in n["deliverables"]) or "工程判定"
            for n in model["nodes"]}


def definitions(model):
    return {
        "Status": gh.options((s, "") for s in gh.STATUS),
        "工程": gh.options((s, "") for s in model["phases"]),
        "成果物": gh.options((s, "") for s in dict.fromkeys(groups(model).values())),
        "タスク": gh.options((n["name"], n["id"]) for n in model["nodes"] if not n["gate"]),
        "工程判定": gh.options((n["name"], n["id"]) for n in model["nodes"] if n["gate"]),
    }


def issue_body(node, data, phase, group):
    marker = f"<!-- roadmap-init {node['id']} -->"
    lines = ["### タスク", "", node["name"], "", f"{node['id']} · {phase} · {group}", "", node["out"]]
    if node.get("when"):
        lines += ["", "適用条件　" + node["when"] + "。適用の判断を案件設定に残す。"]
    names = {t["id"]: t["name"] for t in data["tasks"] + data["gates"]}
    for timing, label in [("start", "着手条件"), ("finalize", "確定時の参照元")]:
        lines += ["", "### " + label, ""]
        edges = [d for d in data["dependencies"] if d["to"] == node["id"] and d["timing"] == timing]
        for d in edges:
            state = {"draft": "草案", "confirmed": "確定", "verified": "検証済み"}[d["requiredState"]]
            condition = "　" + d["when"] if d.get("when") else ""
            lines.append(f"- {d['from']} {names[d['from']]}（{state}）{condition}")
        if not edges:
            lines.append("指定された参照元なし")
    lines += ["", "### 完了条件", ""] + ["- [ ] " + s for s in node["criteria"]]
    if node["gate"]:
        lines += ["", "対象版、判定者、判断の根拠と結果を記録する。"]
    return marker, "\n".join(lines + ["", marker])


def settings(repo, slug, project_id, data, model, fields):
    opts = {k: {v["name"]: v["id"] for v in row["options"]} for k, row in fields.items()}
    config = {"project": slug, "processVersion": data["version"], "repository": repo, "id": project_id,
              "documents": {}, "applicability": {}, "stagesFile": "stages.json",
              "fields": {k: fields[k]["id"] for k in ("Status", "工程", "タスク", "工程判定")},
              "statuses": {opts["Status"][name]: name for name in gh.STATUS}}
    stages = {"phases": opts["工程"], "stages": {}, "groups": {}, "groupField": fields["成果物"]["id"]}
    plans = []
    outputs = groups(model)
    for node in model["nodes"]:
        key, name = node["id"], node["name"]
        category = "工程判定" if node["gate"] else "タスク"
        phase = model["phases"][node["p"]]
        group = outputs[key]
        marker, body = issue_body(node, data, phase, group)
        if not node["gate"]:
            stages["stages"][name] = [opts[category][name], phase]
            stages["groups"][name] = opts["成果物"][group]
        pairs = [("Status", "Backlog"), ("工程", phase), ("成果物", group), (category, name)]
        plans.append({"id": key, "name": name, "phase": phase, "marker": marker, "body": body,
                      "fields": [(fields[k]["id"], opts[k][v]) for k, v in pairs]})
    state = {"project": slug, "processVersion": data["version"], "nodes": {}, "requirements": {}}
    result = evaluate.evaluate(data, config, state)
    if any(row["confirmed"] or row["draftAvailable"] for row in result["nodes"].values()):
        raise ValueError("新規案件に既存の判定があります")
    return config, state, stages, plans


def git(base, *args):
    return subprocess.check_output(["git", "-C", str(base), *args], text=True).strip()


def prepare(base, name, slug, title, public, existing=None):
    # Only directories created for this operation can be resumed.
    record = base / ".git/roadmap-init.json"
    args = dict(name=name, slug=slug, title=title, public=public)
    if record.is_file():
        state = json.loads(record.read_text())
        if any(state[k] != v for k, v in args.items()):
            raise ValueError("再開情報が一致しません")
        if state.get("complete"):
            raise ValueError("初期構築は完了しています")
        repo = gh.repository(name, state.get("repoId") or existing)
    else:
        if base.exists():
            raise ValueError("新規の保存先を指定してください")
        repo = gh.repository(name, existing)
        if existing and gh.api("repos/" + name + "/branches"):
            raise ValueError("指定されたリポジトリには既にブランチがあります")
        base.mkdir(parents=True)
        git(base, "init", "-q", "-b", "main")
        state = dict(args, repoId=repo["id"])
        record.write_text(dump(state))
    if gh.api("repos/" + name + "/branches"):
        raise ValueError("リモートは初期化済みです。上書きしません")
    if "projectId" not in state:
        state["projectId"] = gh.create_board(repo, title)["id"]
        record.write_text(dump(state))
    board = gh.board_info(state["projectId"])
    gh.configure_board(board, repo, public)
    return repo, board


def provision(base, name, slug, title, public, existing=None):
    data = validate.load_process(ROOT / "process")
    model = build()
    if validate.validate_process(data) or model != json.loads((ROOT / "public/generic.json").read_text()):
        raise ValueError("共通定義と図を先に検証してください")
    repo, board = prepare(base, name, slug, title, public, existing)
    print("Project", board["url"], flush=True)
    fields = gh.ensure_fields(board, definitions(model))
    config, state, stages, plans = settings(name, slug, board["id"], data, model, fields)
    milestones = gh.milestones(name, model["phases"])
    numbers = gh.populate(config, plans, milestones)
    return config, state, stages, plans, numbers, board


def render_files(config, state, stages, plans, numbers, board, shared, pin, title, pages=None):
    templates = ROOT / "templates"
    repo = config["repository"]
    rules = (templates / "AGENTS.md.template").read_text()
    rules = rules[rules.index("<!-- BEGIN"):].replace("場所　未指定", "場所　`.development-roadmap/`（固定版のGitサブモジュール）")
    rules += """
- 依存関係と完了条件は共通側の `process/` で確認する。成果物の保存先は案件側の `documents` に登録してから利用する。判定の詳細は [.github/roadmap/README.md](.github/roadmap/README.md) を参照する。
- プロジェクトの進捗と共通定義の判定を区別する。途中のPRは `Refs #番号`、Issue全体の完了を確認できる最終PRだけ `Closes #番号` を使う。
- 影響判定では変更前後と利用先を照合する。担当者の確認や実機試験を代行したことにしない。
"""
    intro = f"# {title}\n\n[カンバン]({board['url']})"
    if pages:
        intro += f" ・ [ロードマップ]({pages}?project={config['project']})"
    intro += """

[工程・Issueの対応と運用手順](.github/roadmap/README.md)

## 開発環境

`git clone --recurse-submodules` で取得する。既にcloneした場合は `git submodule update --init` で採用版の共通定義・Skillsを用意する。
"""
    lines = ["# タスクと判定記録", "",
             f"共通定義 {config['processVersion']} ・ [採用コード](https://github.com/{shared}/tree/{pin})",
             "", "Projectは作業の進捗、state.jsonは根拠のある草案・確定・承認の記録です。新規作成時点には判定記録がありません。未判定のタスクは適用の要否を決めてから進めます。",
             "", "## 運用", "",
             "1. project.json の documents に成果物IDと保存先を、applicability に条件付きタスクの適用理由を登録します。対象要求を state.json の requirements に登録し、関係する版と照合します。",
             "2. 途中のPRは独立した行に `Refs #番号` を書きます。対象Issue全体を完了できる最終PRだけ `Closes #番号` を使います。",
             "3. 完了条件を満たした最終PRを確認したら、最新コミットに対するGitHubのレビュー本文の先頭に `完了条件確認済み P01 #1` の形式で実際のIDと番号を書きます。マージ後に Confirm reviewed tasks の結果と判定記録を照合します。工程判定には別途承認を記録します。",
             "4. 同期にはリポジトリのActions Secret `PROJECT_SYNC_TOKEN` を使います。ProjectとIssueのStatus同期を有効にしてください。認証情報はファイルに含めません。",
             "", "## 共通定義の確認", "",
             "```sh", "python3 -m pip install -r .development-roadmap/process/requirements.txt",
             "python3 .development-roadmap/automation/evaluate.py --project .github/roadmap/project.json --state .github/roadmap/state.json",
             "```", "", "## 初期Issue", "", "| 工程 | ID | 作業 | Issue |", "|---|---|---|---|"]
    for row in plans:
        num = numbers[row["id"]]
        lines.append(f"| {row['phase']} | {row['id']} | {row['name']} | [#{num}](https://github.com/{repo}/issues/{num}) |")
    opts = "\n".join("        - " + json.dumps(name, ensure_ascii=False) for name in stages["stages"])
    files = {
        "README.md": intro, "AGENTS.md": rules,
        ".gitmodules": f'[submodule ".development-roadmap"]\n\tpath = .development-roadmap\n\turl = https://github.com/{shared}.git\n',
        ".gitignore": ".DS_Store\nz-ai/\n.env\n.env.*\n__pycache__/\n.venv/\n",
        ".github/roadmap/README.md": "\n".join(lines) + "\n",
        ".github/roadmap/project.json": dump(config), ".github/roadmap/state.json": dump(state),
        ".github/roadmap/stages.json": dump(stages),
        ".github/ISSUE_TEMPLATE/task.yml": (templates / "task.yml.template").read_text().replace("@OPTIONS@", opts),
        ".github/pull_request_template.md": (templates / "pull_request_template.md").read_text(),
    }
    for name in ("confirm", "project"):
        template = (templates / f"{name}.yml.template").read_text()
        files[f".github/workflows/{name}.yml"] = template.replace("@SHARED@", shared).replace(
            "@REPO@", repo).replace("@PIN@", pin)
    return files


def install(base, files, pin):
    for path, value in files.items():
        write(base / path, value)
    links = base / ".agents/skills"
    links.mkdir(parents=True, exist_ok=True)
    for name in ("deliverable-review", "requirements-engineering"):
        link = links / name
        dest = Path("../../.development-roadmap/skills") / name
        if link.is_symlink() and link.readlink() == dest:
            continue
        link.symlink_to(dest, target_is_directory=True)
    git(base, "add", "--", *files, ".agents/skills/requirements-engineering", ".agents/skills/deliverable-review")
    git(base, "update-index", "--add", "--cacheinfo", f"160000,{pin},.development-roadmap")
    git(base, "diff", "--cached", "--check")


def catalog_entry(config, board, title, details):
    slug = config["project"]
    entry = {"id": slug, "name": title, "board": board["url"], "progress": "progress-" + slug + ".json"}
    if details:
        entry.update(repository=config["repository"], documents=[])
    return entry


def register(entry):
    from scripts.export import project_files
    path = ROOT / "public/projects.json"
    current = json.loads(path.read_text())
    if entry in current:
        return
    projects = [entry, *current]
    list(project_files(projects, path.parent))
    path.write_text(dump(projects))


def finish(args, result, pin):
    base = args.directory
    config, state, stages, plans, numbers, board = result
    pages = None
    if args.catalog != "off":
        owner, slug = args.shared.split("/")
        pages = f"https://{owner}.github.io/{slug}/"
    files = render_files(*result, args.shared, pin, args.title, pages)
    install(base, files, pin)
    if "origin" not in git(base, "remote").splitlines():
        git(base, "remote", "add", "origin", "https://github.com/" + args.repository + ".git")
    if git(base, "remote", "get-url", "origin") != "https://github.com/" + args.repository + ".git":
        raise ValueError("リモートが対象リポジトリと一致しません")
    if git(base, "diff", "--cached", "--name-only"):
        git(base, "commit", "-m", "chore: 共通の開発プロセスと初期タスクを設定する")
    git(base, "push", "-u", "origin", "main")
    record = base / ".git/roadmap-init.json"
    record.write_text(dump(dict(json.loads(record.read_text()), complete=True)))
    if pages:
        register(catalog_entry(config, board, args.title, args.catalog == "details"))
        print("public/projects.json を更新しました。公開前に集計結果を確認してください")
    print("初期化完了", args.repository, board["url"], len(numbers), "Issues")


def parse(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="自分のGitHubアカウント/新規リポジトリ名")
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--slug", required=True, help="ロードマップの案件ID")
    parser.add_argument("--title", required=True)
    parser.add_argument("--public-project", action="store_true")
    parser.add_argument("--empty-repo-id", type=int, help="手動で作成した空の非公開リポジトリの数値ID")
    parser.add_argument("--shared", default="uchimura00/development-roadmap")
    parser.add_argument("--catalog", choices=["off", "counts", "details"], default="off")
    parser.add_argument("--apply", action="store_true", help="指定しない場合は計画の表示のみ")
    args = parser.parse_args(argv)
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9][a-zA-Z0-9_.-]*", name)
               for name in (args.shared, args.repository)):
        parser.error("リポジトリ名が不正です")
    if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", args.slug) or args.slug == "general":
        parser.error("案件IDが不正です")
    if not args.title.strip() or "\n" in args.title or "\r" in args.title:
        parser.error("タイトルが不正です")
    return args


def main():
    args = parse()
    pin = git(ROOT, "rev-parse", "HEAD")
    print(args.repository, "非公開リポジトリ", args.title, "公開Project" if args.public_project else "非公開Project",
          len(build()["nodes"]), "Issues", "カタログ", args.catalog)
    if not args.apply:
        return
    if git(ROOT, "status", "--porcelain", "--", "process", "skills", "templates", "automation"):
        raise ValueError("配布対象の変更をコミットしてから実行してください")
    if args.catalog != "off":
        catalog = json.loads((ROOT / "public/projects.json").read_text())
        if any(row["id"] == args.slug or row.get("repository") == args.repository for row in catalog):
            raise ValueError("既存の登録と重複します")
    result = provision(args.directory, args.repository, args.slug, args.title, args.public_project, args.empty_repo_id)
    finish(args, result, pin)


if __name__ == "__main__":
    main()
