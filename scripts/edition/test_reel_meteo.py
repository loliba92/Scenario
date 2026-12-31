import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_reel as r  # noqa: E402


class ReelTest(unittest.TestCase):
    def test_trente_trois_secondes_et_le_temps_de_lire(self):
        t = r.reperes(r.CARTES)
        self.assertLess(t[-1], 34)
        self.assertGreater(t[1], 7.4)          # le temps de lire, dès la première
        self.assertTrue(all(abs(x / r.TEMPS / 4 - round(x / r.TEMPS / 4)) < .01 for x in t[:-1]))      # chaque image change au début d'une mesure
        self.assertTrue(all(b - a > 7.4 for a, b in zip(t[:-2], t[1:-1])))

    def test_le_resume_n_est_jamais_coupe(self):
        self.assertEqual(r.charte.resume("Une phrase courte. " + "Une autre bien trop longue " * 6 + "."), "Une phrase courte.")
        self.assertEqual(r.charte.resume(""), "")

    def test_les_nouvelles_du_carrousel_et_elles_seules(self):
        items = {k: {"id": k, "titre_fr": f"Nouvelle {k}", "titre": k, "zone": z, "note": n, "climat": {"sens": "off"}} for k, z, n in
                 [("f1", "france", 2), ("f2", "france", 3), ("m1", "international", 4), ("m2", "international", 2), ("m3", "international", 3), ("x", "france", 5)]}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "carrousel.json"
            f.write_text(json.dumps({"date": "2026-12-30", "titres": ["titre réécrit depuis"] * 5, "ids": ["f1", "f2", "m1", "m2", "m3"]}), encoding="utf-8")
            self.assertEqual([t["id"] for _, t in r.nouvelles(items, "2026-12-30", f)], ["m1", "f2", "m3", "f1", "m2"])
            self.assertEqual(r.nouvelles(items, "2026-12-31", f), [])          # carrousel de la veille : pas de Reel


if __name__ == "__main__":
    unittest.main()
