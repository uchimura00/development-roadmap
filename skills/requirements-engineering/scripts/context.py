"""要件定義に必要な共通定義と、指定があれば案件の判定だけを取り出す。"""
import argparse
import json
from pathlib import Path
import sys

# 案件の作業ディレクトリにある同名のスクリプトを読み込まない。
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


def context(args):
    data, project, results = load_inputs(args)
    phase = next((p for p in data["phases"] if p["id"] == "PH-02"), None)
    if not phase:
        raise ValueError("共通定義に要件定義工程 PH-02 がありません")
    tasks = {t["id"]: t for t in data["tasks"] if t["phase"] == phase["id"]}
    base = {"version": data["version"], "project": project.get("project"),
            "requirement": args.requirement, "phase": phase}
    if args.task is None:
        return {
            **base,
            "tasks": [{k: t[k] for k in ("id", "name", "purpose", "deliverables")}
                      for t in tasks.values()],
            "gate": next(g for g in data["gates"] if g["id"] == phase["gate"]),
            "gateEligibility": results.get(phase["gate"]),
        }
    if args.task not in tasks:
        raise ValueError(f"{args.task} は要件定義工程のタスクではありません")

    task = tasks[args.task]
    documents = {d["id"]: d for d in data["deliverables"]}
    paths = project.get("documents", {})
    return {
        **base, "task": task,
        "deliverables": [{**documents[key], "path": paths.get(key)} for key in task["deliverables"]],
        "dependencies": [e for e in data["dependencies"] if e["to"] == args.task],
        "projectApplicability": project.get("applicability", {}).get(args.task),
        "eligibility": results.get(args.task),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", help="タスクID。省略時は要件定義タスクの一覧と工程完了判定")
    parser.add_argument("--project", type=Path, help="案件設定のファイル")
    parser.add_argument("--state", type=Path, help="判定時点の記録")
    parser.add_argument("--requirement", help="対象要求ID")
    args = parser.parse_args()
    if args.state and not args.project:
        parser.error("--state には --project が必要です")
    if args.requirement is not None and not args.state:
        parser.error("--requirement には --state が必要です")
    try:
        result = context(args)
    except (ValueError, OSError, validate.Unresolvable) as exc:
        print(f"入力エラー  {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
