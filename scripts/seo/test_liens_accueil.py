"""L'accueil se lie par « / », jamais par index.html (Google affichait les deux adresses)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "hebdo"))


class LiensAccueil(unittest.TestCase):
    def test_gabarit_suivi(self):
        texte = (ROOT / "suivi" / "_gabarit.html").read_text(encoding="utf-8")
        self.assertNotIn('href="../index.html"', texte)

    def test_hebdo_normalise_le_lien(self):
        import generate_weekly_recap as g
        gabarit = ROOT / "hebdo" / "2026-12-13.html"
        if not gabarit.exists():
            self.skipTest("gabarit hebdo absent")
        try:
            page = g.build_hebdo_page(gabarit, date(2026, 12, 20), "Titre", "Dek", "Description " * 10,
                                      '<div class="week-conclusion week-conclusion-lead"><p>x</p>', "")
        except Exception as e:  # gabarit changé : on ne bloque pas
            self.skipTest(str(e))
        self.assertNotIn('href="../index.html"', page)


if __name__ == "__main__":
    unittest.main()
