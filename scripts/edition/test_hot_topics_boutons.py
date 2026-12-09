import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_hot_topics as g  # noqa: E402


class BoutonsTriTest(unittest.TestCase):
    def test_trois_boutons_avec_l_identifiant(self):
        h = g._boutons_tri("economie-la-bce")
        self.assertIn('data-id="economie-la-bce"', h)
        for action in ("monter", "mardi", "prioriser"):
            self.assertIn(f'data-action="{action}"', h)

    def test_rien_sans_identifiant(self):
        self.assertEqual(g._boutons_tri(None), "")
        self.assertEqual(g._boutons_tri(""), "")

    def test_identifiant_echappe(self):
        h = g._boutons_tri('x"><script>')
        self.assertNotIn("<script>", h)


class CarteSujetPublieTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dossier = tempfile.TemporaryDirectory()
        self.page = Path(self.dossier.name) / "dashboard.html"
        self.page.write_text("<p><!-- HOT-TOPICS:DATE_START -->ancienne date<!-- HOT-TOPICS:DATE_END --></p>\n"
                             "<ul><!-- HOT-TOPICS:LIST_START -->x<!-- HOT-TOPICS:LIST_END --></ul>", encoding="utf-8")
        self.ancien, g.DASHBOARD = g.DASHBOARD, self.page

    def tearDown(self):
        g.DASHBOARD = self.ancien
        self.dossier.cleanup()

    def donnees(self):
        def e(i, titre, statut, edition=None):
            return {"type": "sujet", "id": i, "titre": titre, "statut": statut, "edition": edition, "publie_le": edition}
        return {"sections": [{"cle": "x", "titre": "X", "entrees": [
            e("a", "Un sujet encore à traiter ?", "a_traiter"), e("b", "Un sujet déjà publié ?", "publie", "2026-12-09")]}]}

    def historique(self):
        return [{"date": "2026-12-06", "registre": "X", "section": "X", "accroche": "Un sujet déjà publié ?"},
                {"date": "2026-12-06", "registre": "X", "section": "X", "accroche": "Un sujet encore à traiter ?"}]

    def test_un_sujet_publie_n_a_plus_de_boutons_et_le_dit(self):
        g.update_dashboard_card(date(2026, 12, 9), self.historique(), self.donnees())
        html = self.page.read_text(encoding="utf-8")
        publie, a_traiter = html.split("</li>")[0], html.split("</li>")[1]
        self.assertIn("déjà publié le 09/12", publie)
        self.assertNotIn("ht-btn", publie)
        self.assertIn('data-id="a"', a_traiter)

    def test_rafraichir_ne_change_pas_la_date_du_dernier_passage(self):
        g.update_dashboard_card(date(2026, 12, 9), self.historique(), self.donnees(), maj_date=False)
        self.assertIn("ancienne date", self.page.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
