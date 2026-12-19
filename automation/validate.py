"""開発プロセスの共通定義と任意の案件設定をローカルで検査する。"""
import argparse
from functools import cache
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import sys

try:
    from jsonschema import Draft202012Validator, SchemaError
    from referencing import Registry
    from referencing.exceptions import Unresolvable
except ModuleNotFoundError as exc:
    if __name__ != "__main__":
        raise
    sys.exit(f"{exc.name} が見つかりません。process/requirements.txt の依存を導入してください。")


PROCESS_DIR = Path(__file__).resolve().parents[1] / "process"
COLLECTIONS = ("phases", "deliverables", "tasks", "dependencies", "gates")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON キーの重複「{key}」")
        result[key] = value
    return result


def invalid_number(value):
    raise ValueError(f"JSON の数値に使えない値「{value}」")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                          parse_constant=invalid_number)
    except ValueError as exc:
        raise ValueError(f"{path}  {exc}") from exc


def load_process(directory):
    version = (directory / "VERSION").read_text(encoding="utf-8").rstrip("\r\n")
    return {"version": version, **{k: read_json(directory / f"{k}.json") for k in COLLECTIONS}}


@cache
def validators():
    # 参照先は同梱のスキーマだけに限定し、案件設定の値を使って取得しない。
    schemas = {}
    resources = {}
    for path in sorted((PROCESS_DIR / "schemas").glob("*.schema.json")):
        schema = read_json(path)
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise ValueError(f"{path.name}  {exc.message}") from exc
        if not isinstance(schema, dict) or not schema.get("$id") or schema["$id"] in resources:
            raise ValueError(f"{path.name}  スキーマの $id が未指定または重複")
        if schema.get("$schema") != Draft202012Validator.META_SCHEMA["$id"]:
            raise ValueError(f"{path.name}  JSON Schema Draft 2020-12 を指定してください")
        resources[schema["$id"]] = schema
        schemas[path.name.removesuffix(".schema.json")] = schema

    registry = Registry().with_contents(resources.items())
    for key in ("process", "project", "state"):
        if key not in schemas:
            raise ValueError(f"{key}.schema.json が見つかりません")
    return {key: Draft202012Validator(schema, registry=registry) for key, schema in schemas.items()}


def schema_detail(error):
    # 配列全体や案件設定の内容をエラー出力に展開しない。
    if error.validator == "required":
        missing = [name for name in error.validator_value if name not in error.instance]
        return "不足している必須項目 " + ", ".join(missing)
    if error.validator == "additionalProperties":
        unknown = error.instance.keys() - error.schema.get("properties", {}).keys()
        return "未定義の項目 " + ", ".join(sorted(unknown))
    if error.validator == "uniqueItems":
        return "同じ要素が重複しています"
    if error.validator == "enum":
        return "指定可能な値は " + ", ".join(error.validator_value)
    if error.validator == "const":
        return f"{error.validator_value} を指定してください"
    if error.validator == "type":
        return f"必要な型は {error.validator_value}"
    if error.validator == "pattern":
        return f"値が形式 {error.validator_value} に合いません"
    return f"スキーマ違反（{error.validator or 'この条件では指定不可'}）"


def schema_errors(kind, data):
    errors = []
    for error in validators()[kind].iter_errors(data):
        parts = list(error.absolute_path)
        location = kind
        if kind == "process" and parts:
            name = parts.pop(0)
            location = "VERSION" if name == "version" else f"{name}.json"
        for part in parts:
            location += f"[{part}]" if isinstance(part, int) else f".{part}"
        errors.append(f"{location}  {schema_detail(error)}")
    return list(dict.fromkeys(errors))


def check_ids(items, collection, errors):
    positions = {}
    for i, item in enumerate(items):
        key = item["id"]
        if key in positions:
            errors.append(f"{collection}.json[{i}].id  {key} は [{positions[key]}] と重複")
        else:
            positions[key] = i
    return positions.keys()


def check_assignments(data, ids, errors):
    owners = {}
    for i, phase in enumerate(data["phases"]):
        gate = phase["gate"]
        location = f"phases.json[{i}].gate ({phase['id']})"
        if gate not in ids["gates"]:
            errors.append(f"{location}  未定義の完了判定 {gate}")
        elif gate in owners:
            errors.append(f"{location}  {gate} は {owners[gate]} に割り当て済み")
        else:
            owners[gate] = phase["id"]
    for gate in ids["gates"]:
        if gate not in owners:
            errors.append(f"gates.json  {gate} に対応する工程がありません")

    for i, task in enumerate(data["tasks"]):
        location = f"tasks.json[{i}] ({task['id']})"
        if task["phase"] is not None and task["phase"] not in ids["phases"]:
            errors.append(f"{location}.phase  未定義の工程 {task['phase']}")
        for j, doc in enumerate(task["deliverables"]):
            if doc not in ids["deliverables"]:
                errors.append(f"{location}.deliverables[{j}]  未定義の成果物 {doc}")


def check_dependencies(edges, nodes, errors):
    positions = {}
    for i, edge in enumerate(edges):
        source, target, timing = edge["from"], edge["to"], edge["timing"]
        location = f"dependencies.json[{i}]"
        for side in ("from", "to"):
            if edge[side] not in nodes:
                errors.append(f"{location}.{side}  未定義のタスクまたは完了判定 {edge[side]}")
        if source == target:
            errors.append(f"{location}  {source} の自己参照")
        key = source, target, timing
        if key in positions:
            errors.append(f"{location}  {source} → {target} ({timing}) は [{positions[key]}] と重複")
        else:
            positions[key] = i


def dependency_graph(edges, nodes):
    graph = TopologicalSorter()
    for node in sorted(nodes):
        graph.add((node, "draft"), (node, "start"))
        graph.add((node, "finalize"), (node, "draft"))

    # 草案を使って検証し、その結果で元の案を確定する流れは循環しない。
    for edge in edges:
        if edge["timing"] == "reference":
            continue
        source = "draft" if edge["requiredState"] == "draft" else "finalize"
        graph.add((edge["to"], edge["timing"]), (edge["from"], source))
    return graph


def check_cycle(edges, nodes, errors):
    try:
        dependency_graph(edges, nodes).prepare()
    except CycleError as exc:
        labels = {"start": "着手", "draft": "草案", "finalize": "確定"}
        path = (f"{node}.{labels[stage]}" for node, stage in exc.args[1])
        errors.append("dependencies.json  依存関係の循環  " + " → ".join(path))


def validate_process(data):
    errors = schema_errors("process", data)
    if errors:
        return errors
    ids = {key: check_ids(data[key], key, errors)
           for key in ("phases", "deliverables", "tasks", "gates")}
    check_assignments(data, ids, errors)
    nodes = ids["tasks"] | ids["gates"]
    check_dependencies(data["dependencies"], nodes, errors)
    if not errors:
        check_cycle(data["dependencies"], nodes, errors)
    return errors


def validate_project(data, project):
    errors = schema_errors("project", project)
    if errors:
        return errors
    if project["processVersion"] != data["version"]:
        errors.append(f"processVersion {project['processVersion']} と VERSION {data['version']} が不一致")
    docs = {doc["id"] for doc in data["deliverables"]}
    for doc in project["documents"]:
        if doc not in docs:
            errors.append(f"documents.{doc}  未定義の成果物")
    tasks = {task["id"]: task["applicability"] for task in data["tasks"]}
    for task, decision in project["applicability"].items():
        if task not in tasks:
            errors.append(f"applicability.{task}  未定義のタスク")
        elif tasks[task] == "required" and decision["state"] == "not-applicable":
            errors.append(f"applicability.{task}  共通作業は対象外にできません")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process-dir", type=Path, default=PROCESS_DIR,
                        help="VERSION と5つの JSON のあるディレクトリ（既定は process/）")
    parser.add_argument("--project", type=Path, help="併せて照合する案件の JSON ファイル")
    args = parser.parse_args()
    try:
        data = load_process(args.process_dir)
        errors = validate_process(data)
        if not errors and args.project is not None:
            project = read_json(args.project)
            errors = [f"{args.project}  {e}" for e in validate_project(data, project)]
    except (OSError, ValueError, Unresolvable) as exc:
        errors = [str(exc)]

    if errors:
        for error in errors:
            print(f"検証エラー  {error}", file=sys.stderr)
        return 1
    print(f"共通定義 {data['version']}  検証成功  "
          f"{len(data['phases'])}工程、{len(data['deliverables'])}成果物、"
          f"{len(data['tasks'])}タスク、依存関係{len(data['dependencies'])}件、"
          f"完了判定{len(data['gates'])}件")
    if args.project is not None:
        print(f"案件設定  {args.project}  検証成功")
    return 0


if __name__ == "__main__":
    sys.exit(main())
