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


def edition(pcts=(20, 55, 25), question="Les patrons trouveront-ils un champion ?"):
    cles = ("favorable", "stable", "degrade")
    return {"question_text": question, "cards": {k: {"pct": p, "h3": f"Scénario <strong>{k}</strong>"} for k, p in zip(cles, pcts)}}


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

    def test_editions_publiees_passees_seulement(self):
        self.poser("2026-12-20", edition())
        self.poser("2026-12-22", edition())                       # pas encore publiée
        self.poser("2026-12-19", edition(), publiee=False)
        self.poser("2026-10-02", edition())                       # jamais reprise
        self.poser("2026-12-18", edition(pcts=(40, 40, 20)))     # égalité : pas de bonne réponse unique
        q = quiz.questions_editions(dt.date(2026, 12, 21))
        self.assertEqual([x["j"] for x in q], ["2026-12-20"])
        self.assertEqual(q[0]["c"][1], ["Scénario stable", 55, "central"])      # balises retirées

    def test_page_sans_compte_ni_stockage(self):
        page = quiz.rendre_page({"lex": [{"t": "CAC 40", "d": "Indice </script> boursier"}], "ed": []})
        self.assertIn('id="quiz-banque"', page)
        self.assertNotIn("Indice </script>", page)               # la banque ne peut pas fermer le script
        self.assertNotIn("localStorage", page)
        self.assertNotIn("fetch(", page)
        self.assertIn('href="https://lesscenarios.fr/quiz.html"', page)
        self.assertIn("var B = JSON.parse", page)

    def test_sitemap(self):
        t = "<urlset>\n</urlset>"
        t = quiz.maj_sitemap(t, "2026-12-21")
        self.assertIn("<loc>https://lesscenarios.fr/quiz.html</loc>", t)
        self.assertIn("2026-12-22", quiz.maj_sitemap(t, "2026-12-22"))
        self.assertEqual(quiz.maj_sitemap(t, "2026-12-22").count("quiz.html"), 1)


if __name__ == "__main__":
    unittest.main()
