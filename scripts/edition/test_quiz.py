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

    def test_questions_actu_lues_dans_data_quiz(self):
        f = self.tmp / "quiz.json"
        f.write_text(json.dumps({"questions": [
            {"q": "Où ?", "c": ["Liban", "Mali", "Tchad", "Niger"], "b": 0, "x": "Au Liban.", "lien": "actualite.html#n-1"},
            {"q": "Cassée", "c": ["a", "b"], "b": 0}]}), encoding="utf-8")
        orig = quiz.RACINE
        quiz.RACINE = self.tmp
        try:
            (self.tmp / "data").mkdir()
            f.rename(self.tmp / "data" / "quiz.json")
            q = quiz.questions_actu()
        finally:
            quiz.RACINE = orig
        self.assertEqual([x["q"] for x in q], ["Où ?"])
        self.assertEqual(q[0]["l"], "actualite.html#n-1")

    def test_page_sans_compte_ni_stockage(self):
        page = quiz.rendre_page({"lex": [{"t": "CAC 40", "d": "Indice </script> boursier"}], "actu": []})
        self.assertIn('id="quiz-banque"', page)
        self.assertNotIn("Indice </script>", page)               # la banque ne peut pas fermer le script
        self.assertNotIn("localStorage", page)
        self.assertNotIn("fetch(", page)
        self.assertIn('href="https://lesscenarios.fr/quiz.html"', page)
        self.assertIn("var B = JSON.parse", page)

    def test_partage_de_la_note_sur_les_reseaux(self):
        page = quiz.rendre_page({"lex": [], "actu": []})
        for reseau in ("x.com/intent/post", "bsky.app/intent/compose", "facebook.com/sharer", "linkedin.com/sharing", "wa.me/"):
            self.assertIn(reseau, page)
        self.assertIn("navigator.share", page)
        self.assertIn("Partager ma note", page)

    def test_pas_de_question_reposee_dans_la_visite(self):
        page = quiz.rendre_page({"lex": [], "actu": []})
        self.assertIn("r.splice(0, nA)", page)               # chaque partie retire ses questions de la réserve
        self.assertIn("Vous avez vu toutes les questions de ce niveau", page)
        for n in ("Facile", "Moyen", "Difficile"):
            self.assertIn(n, page)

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
