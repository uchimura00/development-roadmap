"""成果物のレビュー基準と参照関係を抽出する。本文の読み取りと判断は Skill 側で行う。"""
import argparse
import json
from pathlib import Path
import sys

# 案件のディレクトリから実行しても、共通定義と同じ版の判定処理を読み込む。
ROOT = Path(__file__).resolve().parents[3]
if not all((ROOT / "automation" / name).is_file() for name in ("evaluate.py", "validate.py")):
    sys.exit("採用版の development-roadmap 内にある scripts/context.py を実行してください。")
sys.path.insert(0, str(ROOT / "automation"))
try:
    import evaluate
    import validate
except ModuleNotFoundError as exc:
    sys.exit(f"{exc.name} が見つかりません。共通リポジトリと process/requirements.txt を確認してください。")


def load_inputs(args):
    data = validate.load_process(ROOT / "process")
    project = validate.read_json(args.project) if args.project else {}
    if args.state:
        result = evaluate.evaluate(data, project, validate.read_json(args.state), args.requirement)
        return data, project, result["nodes"]
    errors = validate.validate_process(data)
    if not errors and args.project:
        errors = validate.validate_project(data, project)
    if errors:
        raise ValueError("\n".join(errors))
    return data, project, {}


def select(data, task_id, doc_id):
    if task_id is not None and not any(t["id"] == task_id for t in data["tasks"]):
        raise ValueError(f"未定義のタスク {task_id}")
    if doc_id is not None and not any(d["id"] == doc_id for d in data["deliverables"]):
        raise ValueError(f"未定義の成果物 {doc_id}")
    tasks = [t for t in data["tasks"] if (task_id is None or t["id"] == task_id)
             and (doc_id is None or doc_id in t["deliverables"])]
    if task_id is not None and not tasks:
        raise ValueError(f"{task_id} の更新対象に {doc_id} は含まれません")
    doc_ids = {doc_id} if doc_id is not None else {d for t in tasks for d in t["deliverables"]}
    return tasks, doc_ids


def review_context(data, project, results, task_id=None, doc_id=None, requirement=None):
    paths = project.get("documents", {})
    base = {"version": data["version"], "project": project.get("project"), "requirement": requirement}
    if task_id is None and doc_id is None:
        return {**base, "deliverables": [
            {"id": d["id"], "name": d["name"], "path": paths.get(d["id"]),
             "taskIds": [t["id"] for t in data["tasks"] if d["id"] in t["deliverables"]]}
            for d in data["deliverables"]
        ]}

    tasks, doc_ids = select(data, task_id, doc_id)
    ids = {t["id"] for t in tasks}
    phases = {t["phase"] for t in tasks}
    edges = [e for e in data["dependencies"] if e["from"] in ids or e["to"] in ids]
    related = {e[k] for e in edges for k in ("from", "to")} - ids
    items = []
    for task in tasks:
        key = task["id"]
        items.append({
            **task,
            "projectApplicability": project.get("applicability", {}).get(key),
            "eligibility": results.get(key),
            "sources": sorted({e["from"] for e in edges if e["to"] == key}),
            "consumers": sorted({e["to"] for e in edges if e["from"] == key}),
        })

    report = {
        **base,
        "deliverables": [{**d, "path": paths.get(d["id"])}
                         for d in data["deliverables"] if d["id"] in doc_ids],
        "phases": [phase for phase in data["phases"] if phase["id"] in phases],
        "tasks": items,
        "relatedNodes": {
            n["id"]: {"name": n["name"],
                      "documents": {key: paths.get(key) for key in n.get("deliverables", [])}}
            for n in data["tasks"] + data["gates"] if n["id"] in related
        },
    }
    # 文書全体の確認では、個々の依存条件を展開せず関連先のIDだけを示す。
    if task_id is not None:
        report["dependencies"] = edges
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deliverable", help="成果物ID。タスクIDも指定すると両方に該当する範囲に限定")
    parser.add_argument("--task", help="タスクID。成果物IDと両方省くと成果物の一覧を表示")
    parser.add_argument("--project", type=Path, help="案件設定")
    parser.add_argument("--state", type=Path, help="判定記録")
    parser.add_argument("--requirement", help="判定対象の要求ID")
    args = parser.parse_args()
    if args.state and not args.project:
        parser.error("--state には --project が必要です")
    if args.requirement is not None and not args.state:
        parser.error("--requirement には --state が必要です")
    try:
        data, project, results = load_inputs(args)
        report = review_context(data, project, results, args.task, args.deliverable, args.requirement)
    except (OSError, ValueError, validate.Unresolvable) as exc:
        print(f"入力エラー  {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
