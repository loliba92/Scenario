"""L'accueil se lie par « / », jamais par index.html (Google affichait les deux adresses)."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class LiensAccueil(unittest.TestCase):
    def test_gabarit_suivi(self):
        texte = (ROOT / "suivi" / "_gabarit.html").read_text(encoding="utf-8")
        self.assertNotIn('href="../index.html"', texte)


if __name__ == "__main__":
    unittest.main()
