import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_pub as m  # noqa: E402


class ContenuTest(unittest.TestCase):
    def test_rien_sans_matiere(self):
        self.assertIsNone(m.contenu({"genere_le": "2026-12-24", "jours": {}}, {"jours": {}}))


if __name__ == "__main__":
    unittest.main()
