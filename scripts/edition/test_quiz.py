import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quiz  # noqa: E402

GLOSS = ('<dt class="lex-term">CAC 40</dt>\n<dd class="lex-def">Indice boursier de référence de la Bourse de Paris, quarante grandes entreprises.</dd>'
         '<dt class="lex-term">Cac 40</dt><dd class="lex-def">Doublon du même mot, écrit autrement, à ne pas garder deux fois.</dd>'
         '<dt class="lex-term">X</dt><dd class="lex-def">court</dd>')


def edition(stat="1,45 %", phrase="Le taux chinois à 10 ans a touché un plancher de 1,45 %, un record."):
    return {"phrase_a_retenir_stat": stat, "essentiel_box": ["Une question posée ?", phrase],
            "cards": {"favorable": {"pct": 20, "h3": "Scénario"}}}


class QuizTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "prev").mkdir()
        (self.tmp / "arch").mkdir()
        self._orig = (quiz.PREVIEWS, quiz.ARCHIVES)
        quiz.PREVIEWS, quiz.ARCHIVES = self.tmp / "prev", self.tmp / "arch"

    def tearDown(self):
        quiz.PREVIEWS, quiz.ARCHIVES = self._orig

    def poser(self, jour, contenu, publiee=True):
        (self.tmp / "prev" / f"{jour}.content.json").write_text(json.dumps(contenu), encoding="utf-8")
        if publiee:
            (self.tmp / "arch" / f"{jour}.html").write_text("x", encoding="utf-8")

    def test_lexique_sans_doublon_ni_definition_trop_courte(self):
        q = quiz.questions_lexique(GLOSS)
        self.assertEqual([x["t"] for x in q], ["CAC 40"])

    def test_faits_des_editions_publiees_passees_seulement(self):
        self.poser("2026-12-20", edition())
        self.poser("2026-12-01", edition())                       # trop ancienne : pas un fait qu'on a pu voir passer
        self.poser("2026-12-22", edition())                       # pas encore publiée
        self.poser("2026-12-19", edition(), publiee=False)
        self.poser("2026-10-02", edition())                       # jamais reprise
        self.poser("2026-12-18", edition("15 décembre 2026", "Au sommet du 15 décembre 2026, rien."))     # une date : pas un chiffre
        self.poser("2026-12-17", edition("5 ans", "Un sursis de 3 à 5 ans est accordé."))                 # « de 3 à … » : ambigu
        q = quiz.questions_faits(dt.date(2026, 12, 21))
        self.assertEqual([x["j"] for x in q], ["2026-12-20"])
        self.assertEqual(q[0]["p"], "Le taux chinois à 10 ans a touché un plancher de ")
        self.assertEqual(q[0]["a"], ", un record.")
        self.assertEqual(q[0]["o"][0], "1,45 %")

    def test_phrase_qui_parle_d_un_scenario_ecartee(self):
        self.poser("2026-12-20", edition("50 %", "Oui : notre scénario le plus probable (50 %) estime une hausse."))
        self.poser("2026-12-19", edition("30 %", "La probabilité est de 30 % selon nous."))
        self.assertEqual(quiz.questions_faits(dt.date(2026, 12, 21)), [])

    def test_jamais_de_question_sur_les_scenarios(self):
        self.poser("2026-12-20", edition())
        page = quiz.rendre_page(quiz.banque(dt.date(2026, 12, 21)))
        self.assertNotIn("probable", page.split('id="quiz-banque"')[1])
        self.assertNotIn('"pct"', page)

    def test_leurres_meme_unite_et_precision(self):
        self.assertEqual(quiz.leurres("1,45 %"), ["0,14 %", "14,50 %", "0,43 %"])        # nettement éloignés : on peut raisonner
        self.assertEqual(quiz.leurres("44 voix"), ["4 voix", "440 voix", "13 voix"])
        self.assertTrue(all(float(x.split()[0]) < 100 for x in quiz.leurres("80 %")))     # jamais 100 % ou plus

    def test_page_sans_compte_ni_stockage(self):
        page = quiz.rendre_page({"lex": [{"t": "CAC 40", "d": "Indice </script> boursier"}], "faits": []})
        self.assertIn('id="quiz-banque"', page)
        self.assertNotIn("Indice </script>", page)               # la banque ne peut pas fermer le script
        self.assertNotIn("localStorage", page)
        self.assertNotIn("fetch(", page)
        self.assertIn('href="https://lesscenarios.fr/quiz.html"', page)
        self.assertIn("var B = JSON.parse", page)

    def test_seulement_les_mots_courants(self):
        lex = [{"t": "inflation", "d": "x"}, {"t": "dysprosium", "d": "y"}, {"t": "aura", "d": "z"}]
        docs = [quiz._plat("L'inflation recule ; aura-t-on une baisse ?")] * 3 + [quiz._plat("Le dysprosium")]
        self.assertEqual([x["t"] for x in quiz.mots_courants(lex, docs)], ["inflation"])

    def test_sitemap(self):
        t = "<urlset>\n</urlset>"
        t = quiz.maj_sitemap(t, "2026-12-21")
        self.assertIn("<loc>https://lesscenarios.fr/quiz.html</loc>", t)
        self.assertIn("2026-12-22", quiz.maj_sitemap(t, "2026-12-22"))
        self.assertEqual(quiz.maj_sitemap(t, "2026-12-22").count("quiz.html"), 1)


if __name__ == "__main__":
    unittest.main()
