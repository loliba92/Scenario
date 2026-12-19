"""Carrousel de la semaine : choix des actualités et pages (sans Chromium)."""
import collections
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import carrousel as c  # noqa: E402


class TestCarrousel(unittest.TestCase):
    def setUp(self):
        self.donnees = json.loads((a.ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))

    def test_choix_peu_de_repetitions(self):
        choix = c.choisir(self.donnees)
        self.assertLessEqual(len(choix), c.NB)
        self.assertTrue(all(a.niveau_importance(it) >= 2 for it in choix))
        self.assertLessEqual(sum(it["_suite"] for it in choix), c.MAX_SUITES)
        themes = collections.Counter(it.get("theme") for it in choix if it.get("theme"))
        self.assertTrue(all(n <= c.MAX_PAR_THEME for n in themes.values()))
        self.assertEqual(len({it["id"] for it in choix}), len(choix))

    def test_dix_images_au_plus_pour_instagram(self):
        self.assertLessEqual(1 + c.NB + 1, 10)

    def test_agrandir(self):
        self.assertIn("/976/", c.agrandir("https://ichef.bbci.co.uk/ace/standard/240/cpsprodpb/x.jpg"))
        self.assertIn("/1288/644/80/", c.agrandir("https://img.lemde.fr/2026/12/11/243/0/2922/1461/644/322/60/0/a.jpg"))

    def test_pages(self):
        self.assertIn("du 13 au 19 décembre", c.page_couverture(dt.date(2026, 12, 19)))
        fin = c.page_fin()
        self.assertIn("Rien n’est écrit à l’avance.", fin)
        self.assertNotIn("Ni de droite", fin + c.page_couverture(dt.date(2026, 12, 19)) + c.LEGENDE)


if __name__ == "__main__":
    unittest.main()
