import sys
import unittest
from pathlib import Path
from unittest import mock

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

    def test_les_premieres_de_la_une_une_par_affaire(self):
        f = lambda k, titre: {"id": k, "titre_fr": titre}
        une = [f("a", "La Russie bombarde Kiev"), f("b", "Kiev demande des armes"), f("c", "Les prix du pétrole bondissent"), f("d", "Un acteur célèbre meurt"), f("e", "Grève des urgences en France")]
        with mock.patch.object(r.une, "la_une", return_value=une):
            self.assertEqual([x["id"] for x in r.nouvelles({}, ["Un acteur célèbre meurt"])], ["a", "c", "e"])


if __name__ == "__main__":
    unittest.main()
