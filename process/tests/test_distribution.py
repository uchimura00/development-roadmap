from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Distribution(unittest.TestCase):
    def test_agent_template_and_skill_entry_points_are_distributed_together(self):
        rules = (ROOT / "templates/AGENTS.md.template").read_text()
        self.assertEqual(rules.count("<!-- BEGIN development-roadmap -->"), 1)
        self.assertEqual(rules.count("<!-- END development-roadmap -->"), 1)
        for name in ["deliverable-review", "requirements-engineering"]:
            self.assertIn(f"skills/{name}/SKILL.md", rules)
            folder = ROOT / "skills" / name
            self.assertIn("name: " + name, (folder / "SKILL.md").read_text())
            self.assertTrue((folder / "scripts/context.py").is_file())
            self.assertTrue((folder / "agents/openai.yaml").is_file())
