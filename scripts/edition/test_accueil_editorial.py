"""Accueil éditorial (proposition A, 7 décembre 2026) : dernier scénario, duo actualité | signaux, scénarios précédents."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_html as b  # noqa: E402


def carte(kind, pct, titre):
    return (f'<article class="card" data-kind="{kind}"><div class="gauge"><div class="gauge-num">{pct}%</div></div>'
            f'<h3>{titre}</h3><p>…</p></article>')


ARTICLE = {"edition_id": "2026-12-06", "date_str": "2026-12-06", "title": "Une question d'avenir", "image_url": "img/x.webp",
           "domain": next(iter(b.DOMAIN_THEME_SLUGS)), "question": "Que va-t-il se passer ?",
           "scenarios": [{"kind": "favorable", "pct": 30, "titre": "Accord"}, {"kind": "stable", "pct": 50, "titre": "Statu quo"},
                         {"kind": "degrade", "pct": 20, "titre": "Rupture"}]}


class TestExtraction(unittest.TestCase):
    def test_trois_scenarios(self):
        page = carte("favorable", 25, "Un <em>accord</em> &amp; une suite") + carte("stable", 45, "Statu quo") + carte("degrade", 30, "Crise")
        sc = b.extract_scenarios(page)
        self.assertEqual([s["kind"] for s in sc], ["favorable", "stable", "degrade"])
        self.assertEqual(sc[0], {"kind": "favorable", "pct": 25, "titre": "Un accord & une suite"})

    def test_incomplet_ou_vide(self):
        self.assertEqual(b.extract_scenarios(carte("favorable", 25, "A") + carte("stable", 45, "B")), [])
        self.assertEqual(b.extract_scenarios(""), [])
        self.assertEqual(b.extract_scenarios(None), [])


class TestBlocs(unittest.TestCase):
    def test_dernier_scenario(self):
        h = b.build_dernier_scenario(ARTICLE, theme_link_base="themes/")
        self.assertIn('<section class="featured-article" id="dernier-scenario">', h)
        self.assertIn("Le dernier scénario", h)
        self.assertEqual(h.count("<li class=\"hs-"), 3)
        self.assertIn('style="width:50%"', h)
        self.assertIn("50&nbsp;%", h)
        self.assertIn('href="archives/2026-12-06.html"', h)
        self.assertIn('class="hs-dom" href="themes/', h)
        self.assertIn("Lire le scénario", h)

    def test_dernier_scenario_sans_barres_ni_domaine(self):
        a = dict(ARTICLE, scenarios=[], question="")
        h = b.build_dernier_scenario(a)
        self.assertNotIn("hs-sc", h)
        self.assertNotIn("hs-q", h)
        self.assertNotIn("hs-dom", h)

    def test_duo_garde_les_reperes(self):
        h = b.build_duo("", "")
        for repere in ("<!-- actualite:start -->", "<!-- actualite:end -->", "<!-- a-venir:start -->", "<!-- a-venir:end -->"):
            self.assertIn(repere, h)
        self.assertLess(h.index("actualite:start"), h.index("a-venir:start"))
        self.assertIn("ACTU", b.build_duo("ACTU", "SIG"))

    def test_precedents(self):
        self.assertEqual(b.build_precedents([]), "")
        h = b.build_precedents([ARTICLE] * 4)
        self.assertEqual(h.count("<li>"), 4)
        self.assertIn('id="dernieres-editions"', h)
        self.assertIn('href="archives.html"', h)

    def test_css_une_seule_fois(self):
        style = "<style>\nbody{}\n</style>"
        un = b.injecter_css_accueil(style)
        deux = b.injecter_css_accueil(un)
        self.assertEqual(un, deux)
        self.assertEqual(deux.count(b.ACCUEIL_CSS_START), 1)
        self.assertTrue(deux.rstrip().endswith("</style>"))


if __name__ == "__main__":
    unittest.main()
