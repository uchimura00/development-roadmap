"""案件の記録から着手条件・確定条件と不足事項を評価する。外部への書き込みは行わない。"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

if __package__:
    from . import validate
else:
    import validate


def edge_id(edge):
    return f"{edge['from']}:{edge['to']}:{edge['timing']}"


def validate_records(records, definitions, edges, project, scope=None):
    prefix = f"requirements.{scope}." if scope else ""
    for node, record in records.get("nodes", {}).items():
        location = f"{prefix}nodes.{node}"
        if node not in definitions:
            raise ValueError(f"{location}  未定義のID")
        if scope and "approvalRequired" in definitions[node]:
            raise ValueError(f"{location}  工程の判定記録は案件全体で指定してください")
        if "events" in record:
            if definitions[node].get("applicability") != "on-event":
                raise ValueError(f"{location}  事象発生時のタスクではありません")
            ids = [event["id"] for event in record["events"]]
            if len(set(ids)) != len(ids):
                raise ValueError(f"{location}  事象IDの重複")
            decision = project["applicability"].get(node, {}).get("state")
            if decision == "not-applicable" and any(not e["resolved"] for e in record["events"]):
                raise ValueError(f"{location}  未処置の事象があるタスクを対象外にできません")

    for key, rule in records.get("dependencies", {}).items():
        location = f"{prefix}dependencies.{key}"
        edge = edges.get(key)
        if not edge or edge["timing"] == "reference":
            raise ValueError(f"{location}  判定対象の依存関係がありません")
        if scope and edge["scope"] != "affected-requirements":
            raise ValueError(f"{location}  個別要求に限定できない依存関係です")
        if "applicability" in rule:
            if edge["applicability"] != "conditional" or "approvalRequired" in definitions[edge["to"]]:
                raise ValueError(f"{location}  この依存の適用判断は上書きできません")
        if "checks" in rule and edge.get("requiredOutcome") != "supports":
            raise ValueError(f"{location}  検証根拠を要求する依存だけに checks を指定できます")
        if "reviewedRevision" in rule and edge.get("versionPolicy") != "reviewed-revision":
            raise ValueError(f"{location}  確認版を照合する依存ではありません")


def validate_inputs(data, project, state, requirement):
    errors = (validate.validate_process(data) or validate.validate_project(data, project)
              or validate.schema_errors("state", state))
    if errors:
        raise ValueError("\n".join(errors))
    for field in ("project", "processVersion"):
        if project[field] != state[field]:
            raise ValueError(f"案件設定と判定記録の {field} が一致しません")
    scopes = state.get("requirements", {})
    if requirement is not None and requirement not in scopes:
        raise ValueError(f"未登録の要求 {requirement}")
    definitions = {n["id"]: n for n in data["tasks"] + data["gates"]}
    edges = {edge_id(e): e for e in data["dependencies"]}
    validate_records(state, definitions, edges, project)
    for scope, records in scopes.items():
        validate_records(records, definitions, edges, project, scope)
    for i, proof in enumerate(state.get("evidence", [])):
        if proof["source"] not in definitions or proof["requirement"] not in scopes:
            raise ValueError(f"evidence[{i}]  未定義の参照元または未登録の要求")
    return definitions


def issue(code, source, requirement, message):
    return {"code": code, "source": source, "requirement": requirement, "message": message}


def outcome(status, code, message, **data):
    return {"status": status, "code": code, "message": message, **data}


def check_result(passed, code, success, failure, **data):
    if passed:
        return outcome("satisfied", code, success, **data)
    return outcome("blocked", code, failure, **data)


def evidence_result(evidence, source, revision, scope, checks):
    if not checks or not scope or not revision:
        return outcome("blocked", "evidence", "対象要求・検証記録の版・必要な観測条件の指定が不足")
    observations = []
    for check in checks:
        matches = [{"ref": f"state#/evidence/{i}", "result": e["result"]}
                   for i, e in enumerate(evidence)
                   if e["source"] == source and e["revision"] == revision
                   and e["requirement"] == scope and check.items() <= e.items()]
        results = {match["result"] for match in matches}
        verdict = next(iter(results)) if len(results) == 1 else ("conflict" if results else "missing")
        observations.append({**check, "result": verdict, "matches": matches})

    # 保留理由は従来どおり先頭の不足を返し、照合の内訳は全件残す。
    failure = next((c for c in observations if c["result"] != "supports"), None)
    if failure:
        labels = {"missing": "該当する検証結果がない", "refutes": "検証結果が要求を否定",
                  "inconclusive": "検証結果が判定不能", "conflict": "検証結果が一致しない"}
        label = labels[failure["result"]]
        message = f"{label}（{failure['observation']}・{failure['condition']}・{failure['environment']}）"
        return outcome("blocked", "evidence", message, checks=observations)
    return outcome("satisfied", "verified", "指定した全条件で要求を裏付ける検証結果がある", checks=observations)


class Evaluation:
    def __init__(self, data, definitions, project, state):
        self.definitions = definitions
        self.state = state
        self.applicability = project["applicability"]
        self.conditions = defaultdict(list)
        self.scopes = tuple(state.get("requirements", {})) or (None,)
        self.records = {}
        self.rules = {}
        self.results = {}
        self.shared = {}
        for scope in self.scopes:
            overrides = state.get("requirements", {}).get(scope, {})
            # 版や承認だけが前の記録から残らないよう、ID単位で記録を差し替える。
            self.records[scope] = state["nodes"] | overrides.get("nodes", {})
            self.rules[scope] = state.get("dependencies", {}) | overrides.get("dependencies", {})

        self.applies = {}
        for node, definition in definitions.items():
            status = "applicable"
            if definition.get("applicability", "required") != "required":
                status = self.applicability.get(node, {}).get("state", "undecided")
            self.applies[node] = status

        self.incoming = defaultdict(list)
        self.release_nodes = set()
        self.decisions = set()
        for edge in data["dependencies"]:
            if edge["timing"] == "reference":
                continue
            self.incoming[edge["to"], edge["timing"]].append(edge)
            if edge.get("versionPolicy") == "same-build":
                self.release_nodes.update((edge["from"], edge["to"]))
            if edge.get("requiredOutcome") == "approved":
                self.decisions.add(edge["from"])

    def current_build(self, record):
        return bool(self.state.get("build")) and self.state["build"] == record.get("build")

    def state_ref(self, scope, section, key):
        override = self.state.get("requirements", {}).get(scope, {})
        if key in override.get(section, {}):
            token = scope.replace("~", "~0").replace("/", "~1")
            return f"state#/requirements/{token}/{section}/{key}"
        return f"state#/{section}/{key}"

    def record_facts(self, node, scope, record):
        if not record:
            return {}
        facts = {"recordRef": self.state_ref(scope, "nodes", node), "recordedState": record["state"]}
        if "revision" in record:
            facts["revision"] = record["revision"]
        return facts

    def check_source(self, edge, scope, rule):
        source = edge["from"]
        result = self.results[source, scope]
        record = self.records[scope].get(source, {})
        policy = edge.get("versionPolicy")
        facts = self.record_facts(source, scope, record)
        if policy == "same-build":
            facts.update(build=record.get("build"), targetBuild=self.state.get("build"))
            if not self.current_build(record):
                return facts | outcome("blocked", "build", "対象ビルドが未指定または不一致")
        if edge["requiredState"] == "draft":
            if not result["draftAvailable"]:
                return facts | outcome("blocked", "draft", "利用できる草案がない")
        elif not result["confirmed"]:
            return facts | outcome("blocked", "confirmed", "有効な確定記録がない")

        if policy == "reviewed-revision":
            facts["reviewedRevision"] = rule.get("reviewedRevision")
            if not record.get("revision") or facts["reviewedRevision"] != record["revision"]:
                return facts | outcome("blocked", "revision", "参照元の現行版と確認版が未指定または不一致")
        if edge.get("requiredOutcome") == "approved":
            return facts | check_result(record.get("decision") == "approved", "approval",
                                        "承認記録がある", "承認されていない", decision=record.get("decision"))
        if edge.get("requiredOutcome") == "supports":
            return facts | evidence_result(self.state.get("evidence", []), source, record.get("revision"),
                                           scope, rule.get("checks"))
        if edge["requiredState"] == "draft":
            return facts | outcome("satisfied", "draft", "参照元の草案を利用できる")
        return facts | outcome("satisfied", "confirmed", "有効な確定記録がある")

    def dependency_condition(self, edge, scope):
        source = edge["from"]
        key = edge_id(edge)
        rule = self.rules[scope].get(key, {})
        applies = self.applies[source]
        facts = {"dependency": key, "scope": edge["scope"]}
        if rule:
            facts["ruleRef"] = self.state_ref(scope, "dependencies", key)
            if "reason" in rule:
                facts["reason"] = rule["reason"]
        if edge["applicability"] == "conditional":
            # 工程判定と、参照元の対象外を引き継ぐ依存では案件の適用判断を示す。
            gate = "approvalRequired" in self.definitions[edge["to"]]
            decision = rule.get("applicability", "undecided")
            if gate or (applies == "not-applicable" and decision == "undecided"):
                decision = applies
                if source in self.applicability:
                    facts.update(ruleRef=f"project#/applicability/{source}",
                                 reason=self.applicability[source].get("reason"))
            if decision == "not-applicable":
                return facts | outcome("not-applicable", "exempt", "この依存条件は判定から除外")
            if decision == "undecided":
                return facts | outcome("undecided", "condition", f"依存条件が未判定（{edge['when']}）")
        if applies != "applicable":
            if source in self.applicability:
                facts.update(sourceRef=f"project#/applicability/{source}",
                             sourceReason=self.applicability[source].get("reason"))
            return facts | outcome("blocked", "source-applicability", "必要な参照元が対象外または未判定")
        return facts | self.check_source(edge, scope, rule)

    def track(self, node, stage, scope, source, detail):
        self.conditions[node].append({"timing": stage, "source": source, "requirement": scope, **detail})
        if detail["status"] in ("blocked", "undecided"):
            return issue(detail["code"], source, scope, detail["message"])
        return None

    def run_stage(self, node, stage):
        # 案件全体・提供版の不足は一度だけ集計し、全要求に共通の制限として使う。
        common = []
        individual = defaultdict(list)
        if self.applies[node] == "applicable":
            for edge in self.incoming[node, stage]:
                for scope in self.scopes:
                    detail = self.dependency_condition(edge, scope)
                    problem = self.track(node, stage, scope, edge["from"], detail)
                    if problem:
                        if edge["scope"] == "affected-requirements":
                            individual[scope].append(problem)
                        else:
                            common.append(problem)
        self.shared[node, stage] = common
        for scope in self.scopes:
            self.step(node, stage, scope, individual[scope])

    def completion_conditions(self, node, record):
        if not record:
            yield outcome("blocked", "own-draft", "自分の成果が未登録")
            return
        yield check_result(record.get("criteriaMet"), "criteria",
                           "完了条件を満たす記録がある", "完了条件の充足が未確認")
        if node in self.release_nodes:
            yield check_result(self.current_build(record), "build", "対象ビルドが一致",
                               "自分の成果の対象ビルドが未指定または不一致",
                               build=record.get("build"), targetBuild=self.state.get("build"))
        decision = record.get("decision")
        if self.definitions[node].get("approvalRequired"):
            yield check_result(decision == "approved", "approval",
                               "工程の承認記録がある", "工程の承認が必要", decision=decision)
        elif node in self.decisions:
            yield check_result(decision in ("approved", "rejected"), "decision",
                               "承認または見送りの判断を記録済み", "承認または見送りの判断が未確定",
                               decision=decision)
        if self.definitions[node].get("applicability") == "on-event":
            if not record.get("events"):
                yield outcome("blocked", "events", "対象となる事象が未登録")
            for event in record.get("events", []):
                event_id = event["id"]
                if event["resolved"]:
                    yield outcome("satisfied", "event-resolved", f"事象 {event_id} は処置済み", eventId=event_id)
                else:
                    yield outcome("blocked", "event-open", f"事象 {event_id} が未処置", eventId=event_id)

    def step(self, node, stage, scope, blocked):
        record = self.records[scope].get(node, {})
        applies = self.applies[node]
        if stage == "start":
            if applies != "applicable":
                message = "対象外" if applies == "not-applicable" else "適用が未判定"
                blocked.append(issue("applicability", node, scope, message))
            ready = not blocked and not self.shared[node, stage]
            self.results[node, scope] = {"canStart": ready, "startBlockers": blocked}
            return

        row = self.results[node, scope]
        if stage == "draft":
            current = node not in self.release_nodes or self.current_build(record)
            row["draftAvailable"] = row["canStart"] and bool(record) and current
            return

        if applies == "applicable":
            facts = self.record_facts(node, scope, record)
            for condition in self.completion_conditions(node, record):
                problem = self.track(node, stage, scope, node, facts | condition)
                if problem:
                    blocked.append(problem)
        row["canFinalize"] = row["canStart"] and not blocked and not self.shared[node, stage]
        row["finalizeBlockers"] = blocked
        # 確定可能という判断だけで、参照先へ確定済みの成果を渡さない。
        row["confirmed"] = row["canFinalize"] and record.get("state") == "confirmed"

    def report(self, node, requirement):
        scopes = self.scopes
        conditions = self.conditions[node]
        if requirement and "approvalRequired" not in self.definitions[node]:
            scopes = (requirement,)
            # 案件全体・提供版の依存は、選択した要求の可否にも影響する。
            conditions = [item for item in conditions
                          if item.get("scope") in ("project", "release") or item["requirement"] == requirement]
        rows = [self.results[node, scope] for scope in scopes]
        report = {"applicability": self.applies[node], "conditions": conditions}
        if node in self.applicability:
            report["applicabilityRef"] = f"project#/applicability/{node}"
            report["applicabilityReason"] = self.applicability[node].get("reason")
        for key in ("canStart", "draftAvailable", "canFinalize", "confirmed"):
            report[key] = all(row[key] for row in rows)
        distinct = {}
        for stage, key in (("start", "startBlockers"), ("finalize", "finalizeBlockers")):
            blockers = self.shared[node, stage] + [b for row in rows for b in row[key]]
            distinct.update((tuple(b.items()), b) for b in blockers)
            report[key] = list(distinct.values())
        return report


def evaluate(data, project, state, requirement=None):
    definitions = validate_inputs(data, project, state, requirement)
    evaluation = Evaluation(data, definitions, project, state)
    graph = validate.dependency_graph(data["dependencies"], definitions)
    for node, stage in graph.static_order():
        evaluation.run_stage(node, stage)
    return {
        "project": project["project"], "processVersion": data["version"],
        "build": state.get("build"), "requirement": requirement,
        "nodes": {node: evaluation.report(node, requirement) for node in definitions}
    }


def print_records(item):
    for field, ref, label in (("reason", "ruleRef", "依存条件"), ("sourceReason", "sourceRef", "参照元の適用判断")):
        if ref in item:
            print(f"    {item.get(field) or label}  {item[ref]}")
    facts = [item["recordRef"]] if "recordRef" in item else []
    if "recordedState" in item:
        facts.append("草案" if item["recordedState"] == "draft" else "確定記録")
    for key, label in (("revision", "現行版"), ("reviewedRevision", "確認版"),
                       ("build", "記録ビルド"), ("targetBuild", "対象ビルド")):
        if key in item:
            facts.append(f"{label} {item[key] or '未指定'}")
    if "decision" in item:
        decisions = {"approved": "承認", "rejected": "見送り", "pending": "判断待ち", None: "判断未登録"}
        facts.append(decisions[item["decision"]])
    if facts:
        print("    " + "  ".join(facts))


def print_condition(item):
    status = {"satisfied": "充足", "not-applicable": "対象外", "undecided": "未判定", "blocked": "保留"}
    labels = {"supports": "肯定", "refutes": "否定", "inconclusive": "判定不能",
              "missing": "記録なし", "conflict": "結果が不一致"}
    stage = "着手" if item["timing"] == "start" else "確定"
    scope = f" [{item['requirement']}]" if item["requirement"] else ""
    print(f"  {stage}  {item['source']}{scope}  {status[item['status']]}  {item['message']}")
    print_records(item)
    for check in item.get("checks", []):
        refs = "  ".join(m["ref"] if m["result"] == check["result"]
                         else f"{m['ref']}（{labels[m['result']]}）" for m in check["matches"])
        print(f"    {check['observation']}・{check['condition']}・{check['environment']}"
              f"  {labels[check['result']]}  {refs}".rstrip())


def print_text(data, result):
    names = {n["id"]: n["name"] for n in data["tasks"] + data["gates"]}
    detailed = len(result["nodes"]) == 1
    for node, row in result["nodes"].items():
        label = f"{node}  {names[node]}"
        applicable = row["applicability"] == "applicable"
        if not applicable:
            print(label, row["startBlockers"][0]["message"])
        else:
            start = "可" if row["canStart"] else "保留"
            finish = "可" if row["canFinalize"] else "保留"
            status = "（確定済み）" if row["confirmed"] else ""
            print(f"{label}  着手{start}  確定{finish}{status}")
        if detailed:
            if row.get("applicabilityReason"):
                print("  ", row["applicabilityReason"], row["applicabilityRef"])
            for item in row["conditions"]:
                print_condition(item)
        if detailed or not applicable:
            continue
        for item in row["finalizeBlockers"]:
            stage = "着手" if item in row["startBlockers"] else "確定"
            scope = f" [{item['requirement']}]" if item["requirement"] else ""
            print(f"  {stage}  {item['source']}{scope}  {item['message']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process-dir", type=Path, default=validate.PROCESS_DIR)
    parser.add_argument("--project", required=True, type=Path, help="案件設定")
    parser.add_argument("--state", required=True, type=Path, help="判定時点の記録")
    parser.add_argument("--node", help="タスクまたは完了判定のIDを指定して条件ごとの理由と根拠を表示")
    parser.add_argument("--requirement", help="対象要求ID。工程判定は常に全要求を確認")
    parser.add_argument("--json", action="store_true", help="機械処理用の JSON を出力")
    args = parser.parse_args()
    try:
        data = validate.load_process(args.process_dir)
        project = validate.read_json(args.project)
        state = validate.read_json(args.state)
        result = evaluate(data, project, state, args.requirement)
        if args.node is not None:
            if args.node not in result["nodes"]:
                raise ValueError(f"未定義のタスクまたは完了判定 {args.node}")
            result["nodes"] = {args.node: result["nodes"][args.node]}
    except (ValueError, OSError, validate.Unresolvable) as exc:
        print(f"入力エラー  {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_text(data, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
