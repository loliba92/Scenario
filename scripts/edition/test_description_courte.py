"""Descriptions de 100 à 160 caractères : question courte complétée."""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "edition"))

import generate_seo_head as g  # noqa: E402


class TestDescriptionFrancaise(unittest.TestCase):
    def test_question_courte_completee(self):
        q = "Le gouvernement tiendra-t-il jusqu'au vote du budget ?"
        d = g._build_description({"date": "2026-10-25", "sujet": {"question_posee": q, "h1": "x"}})
        self.assertTrue(d.startswith(q))
        self.assertTrue(100 <= len(d) <= 160, len(d))

    def test_question_normale_inchangee(self):
        q = "Le gouvernement tiendra-t-il jusqu'au vote du budget de l'année prochaine malgré la pression de l'opposition ?"
        self.assertTrue(100 <= len(q) <= 160)
        d = g._build_description({"date": "2026-10-25", "sujet": {"question_posee": q, "h1": "x"}})
        self.assertEqual(d, q)


if __name__ == "__main__":
    unittest.main()
