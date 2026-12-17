from pathlib import Path
from graphlib import TopologicalSorter
import json
from unittest import TestCase

from scripts.export import validate


class DependencyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        model = json.loads(Path("public/map.json").read_text())
        cls.nodes = {node["id"]: node for node in model["nodes"]}
        cls.groups = model["groups"]
        cls.rows = model["rows"]
        cls.arrows = model["arrows"]
        cls.task_count = len(model["nodes"])

    def test_each_task_appears_once_in_one_deliverable(self):
        self.assertEqual(len(self.nodes), self.task_count)
        self.assertEqual(len({g["id"] for g in self.groups}), len(self.groups))
        tasks = []
        for group in self.groups:
            self.assertTrue(group["name"].strip())
            self.assertTrue(group["rows"])
            for row in group["rows"]:
                self.assertTrue(row)
                tasks.extend(row)
        self.assertCountEqual(tasks, self.nodes.keys())
        by_id = {g["id"]:g for g in self.groups}
        self.assertEqual(len(by_id), 7)
        implementation = {key for key, n in self.nodes.items() if n["p"] == 4}
        self.assertEqual(len(implementation), 9)
        self.assertTrue(implementation.issubset(
            key for row in by_id["code"]["rows"] for key in row))

    def test_each_task_appears_in_one_phase_without_circular_prerequisites(self):
        flat = [key for group in self.rows for row in group for key in row]
        self.assertCountEqual(flat, self.nodes.keys())
        dependencies = TopologicalSorter()
        for phase, group in enumerate(self.rows):
            for row in group:
                for key in row:
                    node = self.nodes[key]
                    self.assertEqual(phase, node["p"])
                    self.assertFalse(set(node["kinds"]) - set(node["refs"]))
                    for source, reason in node["refs"].items():
                        self.assertTrue(reason.strip())
                        kind = node["kinds"].get(source, "base")
                        if kind == "mutual":
                            self.assertEqual(self.nodes[source]["kinds"][key], "mutual")
                            self.assertEqual(self.nodes[source]["p"], phase)
                        else:
                            self.assertIn(kind, ["base", "conditional", "decision"])
                            dependencies.add(key, source)
                            # Findings from a prototype can inform an earlier requirements decision.
                            if kind != "decision":
                                self.assertLess(flat.index(source), flat.index(key), (source, key))
        dependencies.prepare()

    def test_arrows_are_real_and_all_outputs_reach_submission(self):
        for source, target in self.arrows:
            self.assertIn(source, self.nodes[target]["refs"])
        seen = set()
        queue = ["ship"]
        while queue:
            target = queue.pop()
            seen.add(target)
            node = self.nodes[target]
            queue.extend(k for k in node["refs"] if k not in seen and node["kinds"].get(k) != "mutual")
        self.assertEqual(seen, set(self.nodes))

    def test_decisions_and_tests_have_evidence(self):
        for target, sources in {
            "poc": {"limits","quality","fn"}, "rules": {"poc","data","external"},
            "choice": {"limits","external","poc","data"}, "arch": {"choice","external"},
            "spec": {"arch","security"}, "screens": {"choice"}, "nav": {"state"},
            "connect": {"auth","security","cases"}, "local": {"connect","spec"},
            "remote": {"external","auth","adapter"}, "friends": {"local","remote"},
            "chat": {"connect","friends"}, "receipt": {"chat","adapter"},
            "notify": {"chat","receipt","security"}, "share": {"friends","rules"},
            "ranging": {"share","connect","chat","poc"},
            "test": {"cases","poc","ranging","notify","receipt"}
        }.items():
            self.assertTrue(sources.issubset(self.nodes[target]["refs"]), target)

    def test_revisions_are_only_order_numbers(self):
        snapshot = {"updated":"2026-12-17T01:00:00+00:00", "counts":{"wire":{"Done":1}}}
        validate(dict(snapshot, revisions={"wire":1, "choice":0}))
        for invalid in ({"wire":True},{"other":1},{"wire":-1},{"wire":"sensitive"},{"wire":self.task_count+1}):
            with self.assertRaises(ValueError):
                validate(dict(snapshot, revisions=invalid))
