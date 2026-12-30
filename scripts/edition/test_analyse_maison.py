"""Notre propre analyse d'un sujet entre dans le brief, et ses deux dessins dans la page (30 décembre 2026)."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import build_html as bh
import edition_journal as ej
import generate_fallback_brief as g
import pronostic

A = {"sources": [{"id": "ue", "url": "https://a.eu/x"}, {"id": "ici", "url": "https://ici.fr/y"}],
     "faits": [{"affirmation": "Selon nos calculs, 12 centimes.", "sources": ["ue", "ici"], "analyse": True}],
     "a_ne_pas_affirmer": ["Z"], "graphique_chiffres": {"decision": "oui"}}


class TestAnalyse(unittest.TestCase):
    def test_ajout_sans_doublon(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "sujet-x.json").write_text(json.dumps(A), encoding="utf-8")
            brief = {"sources": [{"id": "s1", "url": "https://ici.fr/y"}], "faits_verifies": [{"affirmation": "Autre", "sources": ["s1"]}], "a_ne_pas_affirmer": ["Y"]}
            self.assertTrue(g.ajouter_analyse(brief, "sujet-x", d))
            une = copy.deepcopy(brief)
            g.ajouter_analyse(brief, "sujet-x", d)
            self.assertEqual(brief, une)                                              # deux passages : rien en double
            self.assertEqual(brief["faits_verifies"][0]["sources"], ["ue", "s1"])     # une source déjà citée garde son identifiant
            self.assertEqual([len(brief["sources"]), len(brief["faits_verifies"]), brief["a_ne_pas_affirmer"]], [2, 2, ["Z", "Y"]])
            self.assertFalse(g.ajouter_analyse(brief, "inconnu", d))
            self.assertFalse(g.ajouter_analyse(brief, None, d))

    def test_les_analyses_du_depot_sont_completes(self):
        for f in (g.REPO_ROOT / "data" / "analyses").glob("*.json"):
            a = json.loads(f.read_text(encoding="utf-8"))
            ids = {s["id"] for s in a["sources"]}
            for x in a["faits"]:
                self.assertTrue(set(x["sources"]) <= ids and x["sources"], f.name)
            if a.get("scenarios_prospectifs"):                                         # nos probabilités : complètes, et le pronostic les suit
                self.assertEqual(pronostic.controle(a), [], f.name)
            if a.get("graphique_chiffres"):
                self.assertTrue(bh._barres_valides(a["graphique_chiffres"]["barres"]))

    def test_plusieurs_courbes(self):
        svg = bh._dc_chart_box_html({"lead": "L", "caption": "C", "aria_label": "A", "y_min": 1, "y_max": 2, "repere_y": 2, "y_gridlines": [{"valeur": 2, "label": "2 €"}],
                                     "lignes": [{"nom": "Essence", "points": [[2019, 1], [2020, 2]]}, {"nom": "Gazole", "principale": True, "points": [[2019, 1.5], [2020, 1]]}]})
        self.assertEqual(svg.count("<path"), 2)
        self.assertIn("is-repere", svg)
        self.assertIn("Gazole</text>", svg)

    def test_les_deux_dessins_ne_remplacent_pas_celui_de_la_reponse(self):
        import generate_daily_edition as gde
        jour = "2026-12-30"
        brief = json.loads((g.REPO_ROOT / "editorial-briefs" / f"{jour}.json").read_text(encoding="utf-8"))
        contenu = json.loads((g.REPO_ROOT / "editorial-previews" / f"{jour}.content.json").read_text(encoding="utf-8"))
        g.ajouter_analyse(brief, "economie-l-essence-va-t-elle-repasser-au-dessus-de-2")
        self.assertEqual(gde.validate_brief(brief), [])
        coque = bh.extract_shell((g.REPO_ROOT / "index.html").read_text(encoding="utf-8"))
        page = ej.convertir(bh.assemble_index_html(coque, contenu, brief, jour)[0], jour)
        self.assertEqual([page.count('<figure class="dc-chart-box">'), page.count('<figure class="dc-chart-box courbe">')], [1, 1])
        self.assertIn('class="reponse-nette', page)
        self.assertIn('class="eventail"', page)


if __name__ == "__main__":
    unittest.main()
