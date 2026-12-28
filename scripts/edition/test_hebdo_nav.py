"""La page du récap de la semaine : présentation du site, un sujet par jour, aucun chiffre inventé."""
import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hebdo"))
import generate_weekly_recap as g

JOUR = {"titre": "L'ONU cherche son chef", "fait": "Onze votes n'ont rien donné.", "prevision": "Un accord attendra 2027"}


class PageHebdo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eds = [g.read_edition(date(2026, 12, 21 + i), False) for i in range(7)]

    def test_page(self):
        page = g.build_hebdo_page(date(2026, 12, 27), "Un titre", "Description", [JOUR] * 7, self.eds)
        self.assertIn('class="journal', page)
        self.assertNotIn("fonts.googleapis", page)
        self.assertEqual(page.count('<article class="fl">'), 7)
        self.assertNotIn('href="../index.html"', page)
        self.assertNotIn("{{", page)
        for f in re.findall(r'(?:src|href)="\.\./([^"?#]+)', page):
            self.assertTrue((g.ROOT / f).exists(), f)
        self.assertRegex(page, r"<title>On refait le scénario de la semaine — (.+?) — Scénario</title>")

    def test_nombre_invente_ou_jour_incomplet(self):
        faux = dict(JOUR, fait="Le vote a réuni 187 pays.")
        r = g.jours_verifies([faux, {"titre": "x"}, None, dict(JOUR, prevision="Tout va bien")], self.eds, ["phrase"] * 7)
        self.assertEqual([x["fait"] for x in r], ["phrase"] * 3 + [JOUR["fait"]] + ["phrase"] * 3)
        self.assertEqual(r[0]["titre"], self.eds[0]["h1"])

    def test_consigne(self):
        c = g.build_prompt(g.build_llm_input(self.eds))
        self.assertIn(g.pedagogie.REGLE_TITRES, c)
        self.assertIn('"jours": [{"titre"', c)


if __name__ == "__main__":
    unittest.main()
