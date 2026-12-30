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

    def test_choix_sans_repetition(self):
        zones = c.choisir(self.donnees)
        self.assertEqual(set(zones), {"france", "international"})
        for liste in zones.values():
            self.assertLessEqual(len(liste), c.CANDIDATES)
            themes = collections.Counter(it.get("theme") for it in liste if it.get("theme"))
            self.assertTrue(all(n <= c.MAX_PAR_THEME for n in themes.values()))
        choix = [it for liste in zones.values() for it in liste]
        self.assertEqual(len({it["id"] for it in choix}), len(choix))
        noms = [n for it in choix for n in c.personnes(c.climat.titre_lisible(it))]
        self.assertEqual(len(noms), len(set(noms)))
        self.assertIn("Emmanuel Macron", c.personnes("Emmanuel Macron au Liban"))

    def test_dix_images_au_plus_pour_instagram(self):
        self.assertLessEqual(c.g.MAX_NOUVELLES + 1, 10)              # la première nouvelle est en couverture

    def test_pages_dans_le_style_de_la_meteo(self):
        nouvelle = lambda titre, n: {"id": titre, "sens": "off", "titre": titre, "photo": "data:,", "source": "", "fiche": {"date": "2026-12-22", "medias": [str(i) for i in range(n)], "liens": [{"source": "Le Monde"}]}}
        x = {"tuiles": [{"nom": "France", "titres": [nouvelle("Le Sénat vote le budget", 5), nouvelle("La SNCF supprime des trains", 4)]}, {"nom": "Monde", "titres": [nouvelle("Chili : un vote", 6)]}]}
        pages = c.pages(x, dt.date(2026, 12, 27))
        self.assertEqual(len(pages), 3)
        for attendu in ("Du 21 au 27 décembre", "On rembobine\u00a0: les 3 actus de la semaine", "Le\u00a0Sénat vote le budget", "Source\u00a0: Le Monde et 4 autres médias"):
            self.assertIn(attendu, pages[0].replace("\u202f", "\u00a0"))
        self.assertIn("22 décembre", pages[1])                       # le jour de chaque nouvelle
        self.assertNotIn("Glissez", "".join(pages))


if __name__ == "__main__":
    unittest.main()
