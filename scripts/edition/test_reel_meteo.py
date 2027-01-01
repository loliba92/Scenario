import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_reel as r  # noqa: E402


class ReelTest(unittest.TestCase):
    def test_la_plus_forte_des_la_premiere_image_et_le_temps_de_lire(self):
        for m in r.film.DECOR["musiques"]:
            depuis, t = r.reperes(m)
            self.assertEqual(len(t), r.CARTES + 2, m["fichier"])
            self.assertTrue(t[0] == 0 and 34 < t[-1] < 38 and depuis > 0, m["fichier"])
            self.assertTrue(all(b - a > 6.4 for a, b in zip(t[:-2], t[1:-1])), m["fichier"])          # le temps de lire chaque nouvelle
            self.assertTrue(3 < m["ouverture"] - depuis < 5.5, m["fichier"])          # les bandes noires s'ouvrent pendant la première nouvelle

    def test_musiques_et_plans_du_film(self):
        for m in r.film.DECOR["musiques"]:
            self.assertTrue((r.film.FILMS / m["fichier"]).exists() and len(m["coupes"]) == 13 and m["coupes"] == sorted(m["coupes"]), m["fichier"])
            self.assertLess(m["ouverture"] + 1.3, m["coupes"][0] + .01)
        self.assertEqual([p for k in ("debut", "titre", "fin", "gestes") for p in r.film.DECOR[k] if k != "fin" and "y" not in p], [])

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
