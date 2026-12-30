import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_reel as r  # noqa: E402


class ReelTest(unittest.TestCase):
    def test_vingt_secondes_et_le_temps_de_lire(self):
        t = r.reperes(r.CARTES)
        self.assertLess(t[-1], 22)
        self.assertGreater(t[1], 3.5)          # le temps de lire, dès la première
        self.assertTrue(all(abs(x / r.TEMPS / 8 - round(x / r.TEMPS / 8)) < .01 for x in t[:-1]))      # chaque image change sur un « boum » du morceau
        self.assertTrue(all(b - a > 2.7 for a, b in zip(t[:-2], t[1:-1])))
        self.assertLessEqual(t[-1], r.MORCEAU * r.TEMPS)          # la musique couvre toute la vidéo

    def test_le_resume_n_est_jamais_coupe(self):
        self.assertEqual(r.charte.resume("Une phrase courte. " + "Une autre bien trop longue " * 6 + "."), "Une phrase courte.")
        self.assertEqual(r.charte.resume(""), "")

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


    def test_la_france_est_toujours_la(self):
        n = lambda i, sens: {"id": i, "sens": sens, "titre": i, "image": "x"}
        c = {"tuiles": [{"nom": "France", "titres": [], "reserve": [n("f", "off"), n("g", "off"), n("h", "on")]},
                        {"nom": "Monde", "titres": [n("a", "off"), n("c", "on"), n("d", "on")]}, {"nom": "Sciences", "titres": [n("s", "off")]}]}
        items = {k: {"note": 4 if k in "acds" else 2} for k in "fghacds"}
        noms = [x["nom"] for x, _ in r.choisir(c, items)]
        self.assertEqual((noms.count("France"), noms.count("Monde"), len(noms)), (2, 2, 5))
        sans_photo = {"f", "a"}
        trouver = lambda cartes: [xt for xt in cartes if xt[1]["id"] not in sans_photo]
        self.assertEqual([t["id"] for _, t in r.illustrees(c, items, trouver)], ["c", "d", "g", "h", "s"])      # la photo de f refusée : g et h

if __name__ == "__main__":
    unittest.main()
