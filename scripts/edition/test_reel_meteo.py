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

    def test_les_plus_importantes_une_par_affaire(self):
        def it(k, note, titre, **x):
            fiche = {"id": k, "titre": titre, "titre_fr": titre, "en_clair": "Un fait.", "note": note, "zone": "international", "date": "2027-01-01T10:00:00+00:00", "medias": []}
            return fiche | {"titre_relu": r.reseaux.a.marque_titre(fiche)} | x
        fiches = [it("a", 5, "La Russie bombarde Kiev"), it("b", 5, "La Russie bombarde encore Kiev"), it("c", 4, "Les prix du pétrole bondissent"), it("d", 3, "Une petite nouvelle"),
                  it("e", 4, "Grève des urgences en France"), it("f", 4, "Un acteur célèbre meurt"), it("g", 5, "Titre douteux", titre_a_revoir="x"), it("h", 5, "Un titre jamais relu", titre_relu=None)]
        with mock.patch.object(r.climat, "dernieres_24h", lambda d, h: fiches):
            d = {"genere_le": "2027-01-01"}
            self.assertEqual({x["id"] for x in r.importantes(d)}, {"a", "b", "c", "e", "f"})
            self.assertEqual([x["id"] for x in r.nouvelles(d, [], lambda p: {"ordre": [{"n": n} for n in (3, 1, 3, 4, 5, 99)]})], [r.importantes(d)[n]["id"] for n in (2, 0, 3, 4)])
            secours = [x["id"] for x in r.nouvelles(d, ["Un acteur célèbre meurt"], lambda p: {})]          # modèle muet : les notes, une par affaire, rien de déjà montré
            self.assertEqual(len({"a", "b"} & set(secours)), 1)
            self.assertNotIn("f", secours)


if __name__ == "__main__":
    unittest.main()
