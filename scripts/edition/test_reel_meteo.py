import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_reel as r  # noqa: E402


class ReelTest(unittest.TestCase):
    def test_la_musique_laisse_le_temps_de_lire(self):
        m = r.film.DECOR["musique_reel"]
        self.assertTrue((r.film.FILMS / m["fichier"]).is_file())
        self.assertIn("CC BY", m["credit"])          # citer l'auteur est la condition de la licence
        t = [m["ouverture"], *m["coupes"], m["fin"]]
        self.assertTrue(len(m["coupes"]) == r.CARTES and 2.5 < t[0] < 5.5 and t[-1] < 40, t)
        self.assertTrue(all(b - a > 6.4 for a, b in zip(t[:-2], t[1:-1])), t)          # le temps de lire chaque nouvelle

    def test_plans_du_film(self):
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
