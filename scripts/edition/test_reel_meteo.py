import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_reel as r  # noqa: E402


class ReelTest(unittest.TestCase):
    def test_trente_secondes_et_le_temps_de_lire(self):
        t = r.reperes(6)
        self.assertLess(t[-1], 30)
        self.assertTrue(all(b - a > 3.5 for a, b in zip(t[:-2], t[1:-1])))

    def test_une_accusation_garde_sa_source(self):
        self.assertEqual(r.titre({"titre": "L'IA a menti"}, {"titre_fr": "L'IA a menti et triché, selon une étude"}), "L'IA a menti, selon une étude")
        self.assertEqual(r.titre({"titre": "Trêve"}, {"titre_fr": "Une trêve"}), "Trêve")

    def test_les_mieux_notees_avec_photo(self):
        n = lambda i, sens, **k: {"id": i, "sens": sens, "titre": i, **k}
        photo = {"image": "x"}
        c = {"tuiles": [{"nom": "France", "titres": [n("f", "on", **photo)]},
                        {"nom": "Monde", "titres": [n("a", "off", **photo), n("b", "off", **photo), n("c", "on", **photo)]},
                        {"nom": "Sciences", "titres": [n("s", "off")]}]}
        items = {k: {"note": v} for k, v in {"a": 3, "b": 5, "c": 4, "f": 2, "s": 5}.items()}
        self.assertEqual([t["id"] for _, t in r.choisir(c, items)], ["b", "c", "a", "f"])      # peu de domaines : une autre nouvelle du monde complète


if __name__ == "__main__":
    unittest.main()
