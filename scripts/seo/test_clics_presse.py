"""Clics de L'actualité vers les journaux : relevé, tableau de bord, et jamais mélangés aux lectures d'éditions."""
import sys
import unittest
from datetime import date
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import update_audience as u

DONNEES = {"hits": [
    {"path": "clic-presse/lemonde.fr", "stats": [{"day": "2026-12-29", "daily": 3}, {"day": "2027-02-10", "daily": 2}]},
    {"path": "clic-presse/liberation.fr", "stats": [{"day": "2027-02-10", "daily": 4}]},
    {"path": "/actualite.html", "stats": [{"day": "2026-12-20", "daily": 50}, {"day": "2027-02-10", "daily": 40}]},
    {"path": "/archives/2026-12-28.html", "stats": [{"day": "2027-02-10", "daily": 7}]}]}


class ClicsPresse(unittest.TestCase):
    def test_compte_par_journal(self):
        clics, vues = u.aggregate_clics(DONNEES, date(2027, 2, 11))
        self.assertEqual(clics, [("lemonde.fr", 2, 5), ("liberation.fr", 4, 4)])
        self.assertEqual(vues, 40)

    def test_hors_des_lectures(self):
        self.assertEqual(u.aggregate_per_day(DONNEES), {"2027-02-10": 7})

    def test_tableau(self):
        h = u.bloc_clics(*u.aggregate_clics(DONNEES, date(2027, 2, 11)))
        self.assertIn("<td>lemonde.fr<", h)
        self.assertIn("<td>56 %</td><td>2</td><td>5</td>", h)
        self.assertIn("6 clics pour 40 visites", h)
        self.assertIn("Aucun clic", u.bloc_clics([], 0))

    def test_en_place(self):
        for nom in ("actualite.html", "scripts/edition/actualite_gabarit_journal.html"):
            self.assertIn('src="assets/clics-presse.js"', (u.ROOT / nom).read_text(encoding="utf-8"))
        self.assertIn(u.CLICS_DEBUT, u.DASHBOARD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
