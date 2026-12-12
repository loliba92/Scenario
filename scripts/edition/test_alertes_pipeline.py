import datetime as dt
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import alertes_pipeline as ap  # noqa: E402


class AlertesPipelineTest(unittest.TestCase):
    def test_alerte_garde_le_type_et_un_debut_de_message(self):
        al = ap.alerte("Explications", AttributeError("x" * 500 + "\nsuite"))
        self.assertEqual(al["etape"], "Explications")
        self.assertTrue(al["detail"].startswith("AttributeError: xxx"))
        self.assertLessEqual(len(al["detail"]), ap.DETAIL_MAX)
        self.assertNotIn("\n", al["detail"])

    def test_ecrire_ecrit_le_bilan_meme_vide(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "alertes.json"
            quand = dt.datetime(2026, 12, 12, 4, 5, 16, tzinfo=dt.timezone.utc)
            ap.ecrire([], chemin, quand)
            self.assertEqual(json.loads(chemin.read_text()), {"genere_le": "2026-12-12T04:05:16Z", "alertes": []})
            ap.ecrire([ap.alerte("Rubriques", "panne")], chemin, quand)
            self.assertEqual(json.loads(chemin.read_text())["alertes"][0]["etape"], "Rubriques")

    def test_une_etape_en_echec_est_enregistree(self):
        a.ALERTES.clear()

        def casse(donnees):
            raise TypeError("note vide")
        with unittest.mock.patch("builtins.print"):
            a.etape_sans_bloquer("Contrôle de l'actualité", casse, {})
        self.assertEqual([x["etape"] for x in a.ALERTES], ["Contrôle de l'actualité"])
        self.assertIn("TypeError", a.ALERTES[0]["detail"])
        a.ALERTES.clear()

    def test_appel_du_workflow_quand_le_script_s_arrete(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "alertes.json"
            with unittest.mock.patch.object(ap, "CHEMIN", chemin), unittest.mock.patch("builtins.print"):
                ap.main(["Page actualité"])
            bilan = json.loads(chemin.read_text())
            self.assertEqual(bilan["alertes"][0]["etape"], "Page actualité")


if __name__ == "__main__":
    unittest.main()
