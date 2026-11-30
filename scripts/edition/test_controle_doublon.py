import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controle_doublon as cd  # noqa: E402

JOURNAL = """- 15.09.2026 — [Fusion nucléaire : la promesse enfin tenue ?](../archives/2026-09-15.html)
- 20.10.2026 — [Terres rares : le nouveau pétrole ?](../archives/2026-10-20.html)
"""


def brief(date, h1):
    return {"date": date, "sujet": {"h1": h1}}


class ControleDoublonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.journal = self.tmp / "journal.md"
        self.journal.write_text(JOURNAL, encoding="utf-8")
        self.acceptes = self.tmp / "acceptes.json"

    def test_meme_titre_bloque(self):
        e = cd.verifier(brief("2026-12-01", "Fusion nucléaire : la promesse enfin tenue ?"),
                        self.journal, self.acceptes)
        self.assertEqual(len(e), 1)
        self.assertIn("2026-09-15", e[0])

    def test_titre_reformule_bloque(self):
        e = cd.verifier(brief("2026-12-01", "Fusion nucléaire : la promesse industrielle tenue enfin ?"),
                        self.journal, self.acceptes)
        self.assertTrue(e)

    def test_sujet_nouveau_passe(self):
        self.assertEqual(cd.verifier(brief("2026-12-01", "Démographie : le monde vieillit-il trop vite ?"),
                                     self.journal, self.acceptes), [])

    def test_formule_commune_ne_suffit_pas(self):
        self.assertEqual(cd.verifier(brief("2026-12-01", "Eau : la ressource peut-elle tenir ?"),
                                     self.journal, self.acceptes), [])

    def test_exception_acceptee_par_date(self):
        self.acceptes.write_text(json.dumps({"dates": {"2026-12-01": "validé"}}), encoding="utf-8")
        self.assertEqual(cd.verifier(brief("2026-12-01", "Fusion nucléaire : la promesse enfin tenue ?"),
                                     self.journal, self.acceptes), [])

    def test_edition_du_jour_ne_se_compare_pas_a_elle_meme(self):
        self.assertEqual(cd.verifier(brief("2026-09-15", "Fusion nucléaire : la promesse enfin tenue ?"),
                                     self.journal, self.acceptes), [])

    def test_exception_du_depot_pour_le_1er_decembre(self):
        self.assertIn("2026-12-01", cd.dates_acceptees())


if __name__ == "__main__":
    unittest.main()
