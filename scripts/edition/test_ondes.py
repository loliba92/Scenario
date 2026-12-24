import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climat_page as p  # noqa: E402
import ondes  # noqa: E402

HISTO = {"jours": {f"2026-12-{n}": {"score": 20 + n} for n in range(18, 25)}}
PAR_JOUR = {f"2026-12-{n}": {"france": {"g": n - 20}, "international": {"g": -3}} for n in range(18, 25)}


class OndesTest(unittest.TestCase):
    def setUp(self):
        self.avant, p.donnees_domaines = p.donnees_domaines, lambda d, nouvelles=3: PAR_JOUR
        self.addCleanup(setattr, p, "donnees_domaines", self.avant)

    def test_le_site_montre_le_graphique_du_carrousel(self):
        h = p.sept_jours({"genere_le": "2026-12-24"}, HISTO)
        for attendu in ("7 jours d’actu", 'class="cl-ondes"', "Toute l’actu", "auj.", "France\u00a0: vendredi −2°", "<b>−3°</b>"):
            self.assertIn(attendu, h)

    def test_trop_peu_de_mesures_pas_de_graphique(self):
        self.assertEqual(p.sept_jours({"genere_le": "2026-12-24"}, {"jours": {}}), "")

    def test_le_dessin_reste_leger_sur_le_site(self):
        self.assertLess(len(p.sept_jours({"genere_le": "2026-12-24"}, HISTO)), 50_000)

    def test_autant_de_fils_que_demande(self):
        zones = ondes.zones("2026-12-24", HISTO, PAR_JOUR)
        self.assertEqual(ondes.dessin(zones, fils=5).count('stroke="rgb('), 5)


if __name__ == "__main__":
    unittest.main()
