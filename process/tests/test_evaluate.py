"""⑤の3事例を共通定義の実データに適用する。案件の記録はすべて架空。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from automation import validate
from automation.evaluate import evaluate


ROOT = Path(__file__).resolve().parents[1]
DATA = validate.load_process(ROOT)
REGISTRATION = "R08 B01 B09 B11 B12 B13 S06"
SHARING = "R09 B07 B11 B13 S06"
DELIVERY = "B05 B07 B08 B11 B13 S03 S04 S06 S07 L01"
CHECK = {"observation": "新規方向値の取得停止", "condition": "停止通知欠落", "environment": "iOS間"}


def choice(applies):
    return "applicable" if applies else "not-applicable"


def recorded_case(options):
    """全作業の確認記録を用意し、個々の試験で条件を一つずつ変える。"""
    enabled = set(options.split())
    identity = {"project": "trial", "processVersion": DATA["version"]}
    project = {**identity, "documents": {}, "applicability": {}}
    state = {**identity, "build": "v2", "nodes": {}, "dependencies": {}, "requirements": {"A": {}}}
    for task in DATA["tasks"]:
        key = task["id"]
        if task["applicability"] != "required":
            project["applicability"][key] = {"state": choice(key in enabled), "reason": "試行の前提"}
            if key not in enabled:
                continue
        record = {"state": "confirmed", "criteriaMet": True, "revision": "r1", "build": "v2"}
        if task["applicability"] == "on-event":
            record["events"] = [{"id": "issue1", "target": "A", "version": "v2", "resolved": True}]
        state["nodes"][key] = record
    for gate in DATA["gates"]:
        state["nodes"][gate["id"]] = {"state": "confirmed", "criteriaMet": True,
                                      "decision": "approved", "build": "v2"}
    state["nodes"]["L03"]["decision"] = "approved"
    for edge in DATA["dependencies"]:
        source, target = edge["from"], edge["to"]
        if source not in state["nodes"] or target not in state["nodes"]:
            continue
        rule = {}
        if edge.get("versionPolicy") == "reviewed-revision":
            rule["reviewedRevision"] = "r1"
        if edge["applicability"] == "conditional" and not target.startswith("G"):
            rule.update(applicability="applicable", reason="試行の前提")
        if edge.get("requiredOutcome") == "supports":
            rule["checks"] = [CHECK.copy()]
        if rule:
            state["dependencies"][f"{source}:{target}:{edge['timing']}"] = rule
    if "R09" in enabled:
        state["evidence"] = [{**CHECK, "source": "R09", "requirement": "A",
                              "revision": "r1", "result": "supports"}]
    return project, state


class Case(unittest.TestCase):
    options = ""

    def setUp(self):
        self.project, self.state = recorded_case(self.options)
        self.nodes = self.state["nodes"]
        self.rules = self.state["dependencies"]

    def draft(self, *ids):
        for key in ids:
            self.nodes[key].update(state="draft", criteriaMet=False)

    def result(self, key, requirement=None):
        return evaluate(DATA, self.project, self.state, requirement)["nodes"][key]


class RegistrationTests(Case):
    options = REGISTRATION

    def undecided_method(self):
        self.draft("R04", "R07", "R08", "B01")
        del self.nodes["B03"]

    def test_01_start_requirements_from_rule_draft(self):
        self.undecided_method()
        self.assertTrue(self.result("R05")["canStart"])

    def test_02_start_screen_before_method(self):
        self.undecided_method()
        self.assertTrue(self.result("B11")["canStart"])

    def test_03_cannot_finalize_screen_before_method(self):
        self.undecided_method()
        self.assertFalse(self.result("B11")["canFinalize"])

    def test_04_wait_for_external_rules(self):
        self.draft("R08")
        self.assertFalse(self.result("B03")["canFinalize"])

    def test_05_wait_for_investigation(self):
        self.draft("B01")
        self.assertFalse(self.result("B03")["canFinalize"])

    def test_06_wait_for_material_acceptance(self):
        self.draft("R10")
        self.assertFalse(self.result("B03")["canFinalize"])

    def test_07_unrelated_acceptance_is_not_a_blocker(self):
        self.draft("R10")
        self.rules["R10:B03:finalize"] = {"applicability": "not-applicable", "reason": "方式に影響なし"}
        self.assertTrue(self.result("B03")["canFinalize"])

    def test_08_screen_after_method_and_review(self):
        self.assertTrue(self.result("B11")["canFinalize"])


class EvidenceTests(Case):
    options = SHARING

    def test_09_start_verification_before_agreement(self):
        self.draft("R02", "R03", "R04", "R05")
        self.assertTrue(self.result("R09")["canStart"])

    def test_10_draft_while_verifying(self):
        self.draft("R09", "R05")
        self.assertTrue(self.result("R05")["draftAvailable"])

    def test_11_cannot_guarantee_before_verification(self):
        self.draft("R09")
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_12_negative_result_can_finish_investigation(self):
        self.state["evidence"][0]["result"] = "refutes"
        self.assertTrue(self.result("R09")["confirmed"])

    def test_13_wrong_observation(self):
        self.state["evidence"][0]["observation"] = "矢印消去"
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_14_wrong_condition(self):
        self.state["evidence"][0]["condition"] = "停止通知あり"
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_15_negative_result_does_not_support_guarantee(self):
        self.state["evidence"][0]["result"] = "refutes"
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_16_wrong_environment(self):
        self.rules["R09:R04:finalize"]["checks"][0]["environment"] = "異なるOS間"
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_17_matching_evidence(self):
        self.assertTrue(self.result("R04")["canFinalize"])


class DeliveryTests(Case):
    options = DELIVERY

    def test_18_finish_without_optional_prototype_or_external_api(self):
        self.assertTrue(self.result("G07")["confirmed"])

    def test_19_no_test_environment(self):
        self.draft("T01")
        self.assertFalse(self.result("T02")["canStart"])

    def test_20_test_record_before_resolution(self):
        self.project, self.state = recorded_case(DELIVERY + " T03")
        self.state["nodes"]["T03"]["events"][0]["resolved"] = False
        self.assertTrue(self.result("T02")["canFinalize"])

    def test_21_unresolved_defect_blocks_evaluation(self):
        self.project, self.state = recorded_case(DELIVERY + " T03")
        self.state["nodes"]["T03"]["events"][0]["resolved"] = False
        self.assertFalse(self.result("T04")["canFinalize"])

    def test_22_wrong_test_build(self):
        self.project, self.state = recorded_case(DELIVERY + " T03")
        self.state["nodes"]["T02"]["build"] = "v1"
        self.assertFalse(self.result("T04")["canFinalize"])

    def test_23_rejection_blocks_release(self):
        self.nodes["L03"]["decision"] = "rejected"
        self.assertTrue(self.result("L03")["confirmed"])
        self.assertFalse(self.result("L04")["canStart"])

    def test_24_wrong_approval_build(self):
        self.state["build"] = "v3"
        for node in self.nodes.values():
            node["build"] = "v3"
        self.nodes["L03"]["build"] = "v2"
        self.assertFalse(self.result("L04")["canStart"])

    def test_25_retested_and_approved_same_build(self):
        self.project, self.state = recorded_case(DELIVERY + " T03")
        self.assertTrue(self.result("G07")["confirmed"])


class RequirementTests(Case):
    options = REGISTRATION + " R09"

    def setUp(self):
        super().setUp()
        self.draft("R09")
        self.state["requirements"]["B"] = {"dependencies": {
            key: {"applicability": "not-applicable", "reason": "遠隔登録に方向の検証は不要"}
            for key in self.rules if key.startswith("R09:")
        }}

    def test_26_unrelated_registration_can_finish(self):
        self.assertTrue(self.result("R05", "B")["canFinalize"])

    def test_27_sharing_waits_for_proof(self):
        self.assertFalse(self.result("R05", "A")["canFinalize"])

    def test_28_whole_phase_waits_for_all_requirements(self):
        self.assertFalse(self.result("G02", "B")["canFinalize"])
        self.assertFalse(self.result("R05")["canFinalize"])


class EligibilityTests(Case):
    def test_no_record_and_no_criteria_do_not_auto_finish(self):
        del self.nodes["P01"]
        row = self.result("P01")
        self.assertTrue(row["canStart"])
        self.assertFalse(row["canFinalize"])
        self.nodes["P01"] = {"state": "confirmed"}
        self.assertFalse(self.result("P01")["confirmed"])

    def test_ready_for_confirmation_is_not_confirmation(self):
        self.nodes["R04"]["state"] = "draft"
        self.assertTrue(self.result("R04")["canFinalize"])
        self.assertFalse(self.result("R04")["confirmed"])
        self.assertTrue(self.result("R05")["canStart"])
        self.assertFalse(self.result("R05")["confirmed"])

    def test_reference_is_informational(self):
        ref = {"from": "G07", "to": "P01", "timing": "reference", "scope": "project",
               "reason": "参考", "applicability": "required"}
        data = {**DATA, "dependencies": DATA["dependencies"] + [ref]}
        del self.nodes["G07"]
        self.assertTrue(evaluate(data, self.project, self.state)["nodes"]["P01"]["confirmed"])

    def test_gate_requires_approval(self):
        del self.nodes["G01"]["decision"]
        self.assertFalse(self.result("G01")["canFinalize"])
        self.assertFalse(self.result("G02")["confirmed"])

    def test_unrelated_criteria_do_not_excuse_unreviewed_revision(self):
        self.nodes["R04"]["revision"] = "r2"
        row = self.result("R05")
        self.assertTrue(row["canStart"])
        self.assertFalse(row["canFinalize"])
        self.assertEqual([(b["source"], b["code"]) for b in row["finalizeBlockers"]],
                         [("R04", "revision")])
        self.rules["R04:R05:finalize"]["reviewedRevision"] = "r2"
        self.assertTrue(self.result("R05")["confirmed"])

    def test_missing_revisions_do_not_match(self):
        del self.nodes["R04"]["revision"]
        del self.rules["R04:R05:finalize"]
        self.assertFalse(self.result("R05")["canFinalize"])

    def test_undecided_task_and_undecided_dependency(self):
        del self.project["applicability"]["R09"]
        self.assertEqual(self.result("R09")["applicability"], "undecided")
        self.assertTrue(self.result("R05")["canStart"])
        self.assertFalse(self.result("R05")["canFinalize"])
        self.assertEqual(self.result("B12")["applicability"], "not-applicable")
        del self.rules["R10:B03:finalize"]["applicability"]
        self.assertIn("condition", [b["code"] for b in self.result("B03")["finalizeBlockers"]
                                     if b["source"] == "R10"])

    def test_undecided_start_dependency(self):
        self.project, self.state = recorded_case(REGISTRATION)
        del self.state["dependencies"]["B11:B12:start"]
        self.assertFalse(self.result("B12")["canStart"])
        self.assertFalse(self.result("B12")["canFinalize"])

    def test_unavailable_mandatory_source_cannot_be_skipped(self):
        self.rules["R09:R04:finalize"] = {"applicability": "applicable", "reason": "今回必要"}
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_gate_checks_other_requirements_even_for_filtered_output(self):
        self.state["requirements"]["B"] = {"nodes": {"R05": {"state": "draft"}}}
        self.assertTrue(self.result("R05", "A")["confirmed"])
        self.assertFalse(self.result("G02", "A")["canFinalize"])

    def test_no_build_or_old_build_cannot_supply_a_draft(self):
        self.nodes["I03"]["build"] = "v1"
        self.assertFalse(self.result("I03")["draftAvailable"])
        del self.state["build"]
        self.assertFalse(self.result("T02")["canStart"])

    def test_applicable_event_needs_every_incident_resolved(self):
        self.project, self.state = recorded_case("T03")
        events = self.state["nodes"]["T03"]["events"]
        events.append({**events[0], "id": "issue2", "resolved": False})
        self.assertFalse(self.result("T03")["confirmed"])
        events.clear()
        self.assertFalse(self.result("T03")["confirmed"])

    def test_active_incident_cannot_be_hidden_as_not_applicable(self):
        self.project, self.state = recorded_case("T03")
        self.project["applicability"]["T03"]["state"] = "not-applicable"
        self.state["nodes"]["T03"]["events"][0]["resolved"] = False
        with self.assertRaisesRegex(ValueError, "T03"):
            self.result("G06")

    def test_proof_must_cover_all_checks_in_the_current_revision(self):
        self.project, self.state = recorded_case(SHARING)
        proof = self.state["evidence"][0]
        checks = self.state["dependencies"]["R09:R04:finalize"]["checks"]
        checks.append({**CHECK, "condition": "別条件"})
        self.assertFalse(self.result("R04")["canFinalize"])
        self.state["evidence"].append({**proof, "condition": "別条件", "revision": "old"})
        self.assertFalse(self.result("R04")["canFinalize"])
        self.state["evidence"][-1]["revision"] = "r1"
        self.assertTrue(self.result("R04")["canFinalize"])
        self.state["evidence"].append({**proof, "result": "refutes"})
        self.assertFalse(self.result("R04")["canFinalize"])

    def test_one_requirement_cannot_use_anothers_proof(self):
        self.project, self.state = recorded_case(SHARING)
        self.state["requirements"]["B"] = {}
        self.assertTrue(self.result("R04", "A")["canFinalize"])
        self.assertFalse(self.result("R04", "B")["canFinalize"])

    def test_reject_mixed_projects_unknown_ids_and_overrides(self):
        invalid = [
            {"project": "other"}, {"processVersion": "8.1.1"},
            {"nodes": {"R99": {"state": "draft"}}},
            {"nodes": {"R01": {"state": "Done"}}},
            {"dependencies": {"R99:R01:start": {}}},
            {"dependencies": {"P01:P02:start": {"applicability": "not-applicable", "reason": "省略"}}},
            {"dependencies": {"R08:G02:finalize": {"applicability": "not-applicable", "reason": "省略"}}},
            {"requirements": {"A": {"dependencies": {"P01:P02:start": {}}}}},
            {"requirements": {"A": {"nodes": {"G01": {"state": "draft"}}}}},
        ]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate(DATA, self.project, {**self.state, **change})


def dependency(row, key):
    match, = [c for c in row["conditions"] if c.get("dependency") == key]
    return match


class ReasonTests(Case):
    options = SHARING

    def test_verification_and_exemption_remain_distinct_with_identical_verdicts(self):
        key = "R09:R05:finalize"
        verified = self.result("R05")
        self.rules[key] = {"applicability": "not-applicable", "reason": "別機能だけが検証対象"}
        exempt = self.result("R05")
        self.assertTrue(verified["canFinalize"] and exempt["canFinalize"])
        proof = dependency(verified, key)
        self.assertEqual((proof["status"], proof["code"]), ("satisfied", "verified"))
        self.assertEqual(proof["revision"], "r1")
        self.assertEqual(proof["checks"][0]["matches"], [{"ref": "state#/evidence/0", "result": "supports"}])
        skipped = dependency(exempt, key)
        self.assertEqual(skipped["status"], "not-applicable")
        self.assertEqual(skipped["reason"], self.rules[key]["reason"])
        self.assertEqual(skipped["ruleRef"], "state#/dependencies/" + key)
        self.assertNotIn("checks", skipped)

    def test_all_observations_and_only_matching_records_are_reported(self):
        key = "R09:R05:finalize"
        self.rules[key]["checks"] += [{**CHECK, "environment": env} for env in ("B", "C", "D", "E")]
        proof = self.state["evidence"][0]
        self.state["evidence"] += [
            {**proof, "environment": "B", "result": "inconclusive"},
            {**proof, "environment": "C", "result": "refutes"},
            {**proof, "environment": "D", "result": "refutes"},
            {**proof, "environment": "D", "result": "supports"},
            {**proof, "environment": "E", "revision": "old"},
        ]
        row = self.result("R05")
        self.assertFalse(row["canFinalize"])
        detail = dependency(row, key)
        self.assertEqual(detail["status"], "blocked")
        self.assertEqual([c["result"] for c in detail["checks"]],
                         ["supports", "inconclusive", "refutes", "conflict", "missing"])
        self.assertEqual(len(detail["checks"][3]["matches"]), 2)
        self.assertEqual(detail["checks"][4]["matches"], [])

    def test_overrides_retain_requirement_and_escaped_pointers(self):
        key = "R09:R05:finalize"
        self.state["requirements"]["B/1~"] = {"dependencies": {
            key: {"applicability": "not-applicable", "reason": "対象外の判断B"}}}
        other = dependency(self.result("R05", "B/1~"), key)
        self.assertEqual(other["ruleRef"], "state#/requirements/B~11~0/dependencies/" + key)
        self.assertNotIn("対象外の判断B", str(self.result("R05", "A")))
        both = self.result("R05")["conditions"]
        self.assertEqual({c["requirement"]: c["status"] for c in both if c.get("dependency") == key},
                         {"A": "satisfied", "B/1~": "not-applicable"})

    def test_project_exemption_and_undecided_are_not_success(self):
        key = "R08:G02:finalize"
        row = dependency(self.result("G02"), key)
        self.assertEqual((row["status"], row["reason"]), ("not-applicable", "試行の前提"))
        self.assertEqual(row["ruleRef"], "project#/applicability/R08")
        del self.project["applicability"]["R08"]
        self.assertEqual(dependency(self.result("G02"), key)["status"], "undecided")

    def test_old_revision_never_reports_successful_evidence(self):
        self.nodes["R09"]["revision"] = "r2"
        detail = dependency(self.result("R05"), "R09:R05:finalize")
        self.assertEqual((detail["status"], detail["code"]), ("blocked", "revision"))
        self.assertEqual((detail["revision"], detail["reviewedRevision"]), ("r2", "r1"))
        self.assertNotIn("checks", detail)

    def test_conflicting_applicability_shows_both_decisions(self):
        self.project["applicability"]["R09"] = {"state": "not-applicable", "reason": "対象端末なし"}
        detail = dependency(self.result("R05"), "R09:R05:finalize")
        self.assertEqual((detail["status"], detail["code"]), ("blocked", "source-applicability"))
        self.assertEqual(detail["reason"], "試行の前提")
        self.assertEqual(detail["sourceReason"], "対象端末なし")
        self.assertNotIn("checks", detail)
        self.project["applicability"]["R09"] = {"state": "undecided"}
        self.assertIsNone(dependency(self.result("R05"), "R09:R05:finalize")["sourceReason"])

    def test_both_skills_return_the_same_basis_for_each_verdict(self):
        key = "R09:R05:finalize"
        with TemporaryDirectory() as tmp:
            project, state = Path(tmp) / "project.json", Path(tmp) / "state.json"
            project.write_text(json.dumps(self.project))
            for status in ("satisfied", "not-applicable"):
                if status == "not-applicable":
                    self.rules[key] = {"applicability": status, "reason": "今回の保証範囲外"}
                state.write_text(json.dumps(self.state))
                for skill in ("requirements-engineering", "deliverable-review"):
                    with self.subTest(skill=skill, status=status):
                        script = ROOT.parent / "skills" / skill / "scripts/context.py"
                        result = json.loads(subprocess.check_output([
                            sys.executable, "-B", script, "--project", project, "--state", state,
                            "--task", "R05", "--requirement", "A",
                        ]))
                        task = result if skill == "requirements-engineering" else result["tasks"][0]
                        row = task["eligibility"]
                        self.assertTrue(row["canFinalize"])
                        proof = dependency(row, key)
                        self.assertEqual(proof["status"], status)
                        if status == "satisfied":
                            self.assertEqual(proof["checks"][0]["matches"][0]["ref"], "state#/evidence/0")
                        else:
                            self.assertEqual(proof["reason"], "今回の保証範囲外")
                            self.assertNotIn("checks", proof)

    def test_start_and_finalize_keep_their_own_approval_and_build(self):
        self.project, self.state = recorded_case(DELIVERY)
        row = self.result("L04")
        for timing in ("start", "finalize"):
            proof = dependency(row, "L03:L04:" + timing)
            self.assertEqual((proof["timing"], proof["decision"]), (timing, "approved"))
            self.assertEqual(proof["build"], proof["targetBuild"])
            self.assertEqual(proof["recordRef"], "state#/nodes/L03")
        self.state["nodes"]["L03"]["build"] = "v1"
        mismatch = dependency(self.result("L04"), "L03:L04:start")
        self.assertEqual((mismatch["status"], mismatch["code"]), ("blocked", "build"))
        self.assertEqual((mismatch["build"], mismatch["targetBuild"]), ("v1", "v2"))

    def test_shared_conditions_include_other_scopes_and_own_criteria(self):
        self.state["requirements"]["B"] = {"nodes": {"P01": {"state": "draft"}}}
        row = self.result("P02", "A")
        self.assertFalse(row["canFinalize"])
        other = [c for c in row["conditions"] if c["requirement"] == "B" and c["timing"] == "finalize"]
        self.assertEqual(other[0]["recordRef"], "state#/requirements/B/nodes/P01")
        self.assertEqual(other[0]["status"], "blocked")
        own = [c for c in row["conditions"] if c["code"] == "criteria"]
        self.assertEqual(own[0]["recordRef"], "state#/nodes/P02")
        self.assertEqual(own[0]["status"], "satisfied")


class CommandTests(unittest.TestCase):
    def command(self, *args):
        return subprocess.run(
            [sys.executable, "-B", ROOT.parent / "automation/evaluate.py",
             "--project", "examples/project.json", "--state", "examples/state.json", *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_example_blockers_and_filter(self):
        result = self.command("--node", "R05", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        nodes = json.loads(result.stdout)["nodes"]
        self.assertEqual(list(nodes), ["R05"])
        self.assertTrue(nodes["R05"]["canStart"])
        self.assertFalse(nodes["R05"]["canFinalize"])
        self.assertEqual(nodes["R05"]["finalizeBlockers"][0]["requirement"], "REQ-02")
        selected = self.command("--node", "R05", "--requirement", "REQ-01")
        self.assertIn("確定可", selected.stdout)
        self.assertNotIn("確定済み", selected.stdout)

    def test_unknown_filters(self):
        for args in (("--node", "R99"), ("--requirement", "unknown")):
            result = self.command(*args)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)

    def test_node_text_distinguishes_evidence_exemption_and_blocker(self):
        supported = self.command("--node", "R05", "--requirement", "REQ-01").stdout
        self.assertIn("充足", supported)
        self.assertIn("通常終了後", supported)
        self.assertIn("state#/evidence/0", supported)
        self.assertNotIn("強制終了後", supported)
        blocked = self.command("--node", "R05", "--requirement", "REQ-02").stdout
        self.assertIn("検証結果が判定不能", blocked)
        self.assertIn("state#/evidence/1", blocked)
        exempt = self.command("--node", "R04", "--requirement", "REQ-02").stdout
        self.assertIn("対象外", exempt)
        self.assertIn("復元試験の結果に依存しない", exempt)
        self.assertNotIn("state#/evidence/", exempt)
