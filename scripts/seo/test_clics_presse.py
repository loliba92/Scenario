"""Trafic du tableau de bord : visites par partie du site, clics vers les journaux, jamais mélangés aux lectures d'éditions."""
import sys
import unittest
from datetime import date
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import update_audience as u

JOUR = date(2027, 2, 11)
DONNEES = {"hits": [
    {"path": "clic-presse/lemonde.fr", "stats": [{"day": "2026-12-29", "daily": 3}, {"day": "2027-02-10", "daily": 2}]},
    {"path": "clic-presse/franceinfo.fr", "stats": [{"day": "2027-02-10", "daily": 4}]},
    {"path": "/actualite.html", "stats": [{"day": "2026-12-20", "daily": 50}, {"day": "2027-02-01", "daily": 40}]},
    {"path": "/climat.html?ref=x", "stats": [{"day": "2027-02-10", "daily": 9}]},
    {"path": "/", "stats": [{"day": "2027-02-10", "daily": 12}]},
    {"path": "/archives/2026-12-28.html", "stats": [{"day": "2027-02-10", "daily": 7}]}]}


class Trafic(unittest.TestCase):
    def test_visites_par_partie(self):
        self.assertEqual(u.visites_par_partie(DONNEES, JOUR),
                         [("Actualité", 0, 40, 90), ("Accueil", 12, 12, 12), ("Météo", 9, 9, 9), ("Scénarios", 7, 7, 7)])

    def test_clics_par_journal(self):
        self.assertEqual(u.clics_par_journal(DONNEES, JOUR), [("franceinfo.fr", 4, 4, 4), ("lemonde.fr", 2, 2, 5)])

    def test_parties(self):
        for chemin, nom in (("/archives.html", "Scénarios"), ("/decryptages/2026-12-28-x.html", "Actualité"), ("/index.html", "Accueil"),
                            ("/hebdo/2026-12-27.html", "Récap de la semaine"), ("/contact.html", "Autres pages")):
            self.assertEqual(u.partie(chemin), nom)

    def test_hors_des_lectures(self):
        self.assertEqual(u.aggregate_per_day(DONNEES), {"2027-02-10": 7})

    def test_tableau(self):
        h = u.bloc_trafic(DONNEES, JOUR)
        self.assertIn("<td>4</td><td>4</td><td>4</td>", h)
        self.assertIn("68 visites", h)
        self.assertIn("6 clics", h)
        self.assertEqual(h.count("<svg"), 2)                       # un dessin pour l'ordinateur, un pour le téléphone
        self.assertIn("afficheront ici", u.bloc_trafic({"hits": [x for x in DONNEES["hits"] if x["path"] == "/actualite.html"]}, JOUR))
        self.assertIn("Aucune visite", u.bloc_trafic({"hits": []}, JOUR))

    def test_beaucoup_de_journaux(self):
        clics = [{"path": f"clic-presse/site{i}.fr", "stats": [{"day": "2027-02-10", "daily": 20 - i}]} for i in range(12)]
        h = u.bloc_trafic({"hits": DONNEES["hits"] + clics}, JOUR)
        self.assertIn(">Autres journaux</text>", h)
        self.assertEqual(h.count('class="fr-b or"'), 2 * (1 + 8))  # L'actualité et huit lignes au plus, dans chaque dessin

    def test_en_place(self):
        for nom in ("actualite.html", "scripts/edition/actualite_gabarit_journal.html"):
            self.assertIn('src="assets/clics-presse.js"', (u.ROOT / nom).read_text(encoding="utf-8"))
        self.assertIn(u.TRAFIC_DEBUT, u.DASHBOARD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
