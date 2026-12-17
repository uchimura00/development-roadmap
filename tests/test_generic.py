from graphlib import TopologicalSorter
import json
from pathlib import Path
from unittest import TestCase


class GenericRoadmapTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads(Path("public/generic.json").read_text())
        cls.tasks = {task["id"]: task for task in cls.model["nodes"]}

    def test_tasks_belong_to_one_phase_and_one_deliverable(self):
        model = self.model
        self.assertEqual(len(model["nodes"]), 46)
        self.assertEqual(len(self.tasks), 46)
        self.assertEqual(len(model["groups"]), 7)
        self.assertEqual(len(set(g["id"] for g in model["groups"])), 7)
        self.assertEqual(len(model["phases"]), len(model["rows"]))
        phase_tasks = []
        for phase, rows in enumerate(model["rows"]):
            self.assertTrue(rows)
            for row in rows:
                for key in row:
                    self.assertEqual(self.tasks[key]["p"], phase)
                    phase_tasks.append(key)
        self.assertCountEqual(phase_tasks, self.tasks.keys())
        grouped = []
        for group in model["groups"]:
            self.assertTrue(group["name"].strip())
            self.assertTrue(group["rows"])
            for row in group["rows"]:
                self.assertTrue(row)
                grouped.extend(row)
        self.assertCountEqual(grouped, self.tasks.keys())

    def test_dependency_reasons_and_direction(self):
        dependencies = TopologicalSorter()
        for key, task in self.tasks.items():
            self.assertTrue(task["name"].strip() and task["out"].strip())
            self.assertLessEqual(task["kinds"].keys(), task["refs"].keys())
            for source, reason in task["refs"].items():
                self.assertIn(source, self.tasks)
                self.assertNotEqual(key, source)
                self.assertTrue(reason.strip())
                kind = task["kinds"].get(source, "base")
                if kind == "mutual":
                    self.assertEqual(self.tasks[source]["kinds"][key], "mutual")
                else:
                    self.assertIn(kind, ("base", "conditional", "decision"))
                    dependencies.add(key, source)
        dependencies.prepare()
        self.assertEqual(self.tasks["choice"]["kinds"]["existing"], "decision")
        self.assertEqual(self.tasks["choice"]["kinds"]["poc"], "decision")
        self.assertTrue({"fn", "existing", "choice", "state"} <= self.tasks["screens"]["refs"].keys())

    def test_arrows_are_unique_references_and_all_tasks_feed_handover(self):
        arrows = self.model["arrows"]
        self.assertEqual(len(arrows), len(set(map(tuple, arrows))))
        for source, target in arrows:
            self.assertIn(source, self.tasks[target]["refs"])
        pending = ["ship"]
        visited = set()
        while pending:
            key = pending.pop()
            if key in visited:
                continue
            visited.add(key)
            task = self.tasks[key]
            pending.extend(k for k in task["refs"] if task["kinds"].get(k) != "mutual")
        self.assertEqual(visited, self.tasks.keys())
