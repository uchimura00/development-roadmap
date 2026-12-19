import json
from pathlib import Path
from unittest import TestCase

from scripts.build_roadmap import build, describe, load


class GenericRoadmapTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads(Path("public/generic.json").read_text())
        cls.nodes = {node["id"]: node for node in cls.model["nodes"]}

    def test_snapshot_matches_source(self):
        self.assertEqual(self.model, build(), "Run python3 scripts/build_roadmap.py")
        self.assertEqual(len(self.nodes), 55)
        self.assertEqual(sum(node["gate"] for node in self.nodes.values()), 7)
        self.assertEqual(len(self.model["groups"]), 10)

    def test_every_task_and_gate_is_visible_once(self):
        phases = load("phases")
        names = {p["id"]: p["name"] for p in phases}
        self.assertEqual(self.model["phases"], [*names.values(), "工程横断"])
        keys = []
        for i, rows in enumerate(self.model["rows"]):
            for row in rows:
                for key in row:
                    self.assertEqual(self.nodes[key]["p"], i)
                    keys.append(key)
            if i < len(phases):
                self.assertEqual(rows[-1], [phases[i]["gate"]])
        self.assertCountEqual(keys, self.nodes)
        for item in load("tasks") + load("gates"):
            node = self.nodes[item["id"]]
            self.assertEqual(node["name"], item["name"])
            self.assertEqual(node["criteria"], item["completionCriteria"])
            if node["gate"]:
                self.assertTrue(node["approval"])
                self.assertEqual(node["deliverables"], [])
                continue
            self.assertEqual(self.model["phases"][node["p"]], names.get(item["phase"], "工程横断"))
            groups = [g["id"] for g in self.model["groups"] if any(item["id"] in row for row in g["rows"])]
            self.assertCountEqual(groups, item["deliverables"])

    def test_each_dependency_keeps_timing_scope_and_reason(self):
        dependencies = load("dependencies")
        self.assertEqual(len(dependencies), 264)
        expected = set()
        for edge in dependencies:
            source, target = edge["from"], edge["to"]
            expected.add((source, target))
            self.assertIn(describe(edge), self.nodes[target]["refs"][source])
        actual = {(s, k) for k, n in self.nodes.items() for s in n["refs"]}
        self.assertEqual(actual, expected)
        arrows = self.model["arrows"]
        self.assertEqual(len(arrows), len(set(map(tuple, arrows))))
        self.assertLessEqual(set(map(tuple, arrows)), actual)

    def test_starting_a_trial_and_confirming_a_rule_are_distinct(self):
        trial = self.nodes["R09"]
        self.assertEqual(set(trial["refs"]), {"R02", "R03"})
        self.assertEqual(trial["requiredRefs"], [])
        rule = self.nodes["R04"]
        self.assertEqual(rule["kinds"]["R09"], "conditional")
        self.assertIn("確認した版", rule["refs"]["R09"])
        self.assertEqual(set(rule["requiredRefs"]), {"R02", "R03"})
        self.assertEqual(self.nodes["B11"]["kinds"]["B12"], "mutual")
        self.assertIn("同一ビルド", self.nodes["G07"]["refs"]["G06"])
