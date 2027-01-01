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

    def test_une_nouvelle_depassee_est_corrigee_ou_laisse_sa_place(self):
        f = lambda k: {"id": k, "titre_fr": f"Titre {k}", "en_clair": f"Texte {k}"}    # noqa: E731
        appel = lambda _: {"nouvelles": [{"n": 1, "avis": "ok"}, {"n": 2, "avis": "corriger", "texte": "Récrit b"}, {"n": 3, "avis": "corriger", "texte": "Inventé"}, {"n": 4, "avis": "retirer"}]}    # noqa: E731
        verif = lambda _: {"textes": [{"n": 2, "fidele": True}, {"n": 3, "fidele": False}]}    # noqa: E731

        def panne(_):
            raise OSError
        choix = [f(k) for k in "abcd"]
        self.assertEqual([x["en_clair"] for x in r.a_l_heure(choix, "ce soir", appel, verif)], ["Texte a", "Récrit b"])
        self.assertEqual([x["id"] for x in r.a_l_heure(choix, "ce soir", appel, panne)], ["a"])          # jamais un texte récrit sans vérification
        self.assertEqual(r.a_l_heure(choix, "ce soir", panne, verif), choix)
        self.assertEqual(r.parution(r.dt.date(2027, 1, 3))[-4:], "20 h")

    def test_ni_grand_mot_etranger_ni_decor_quelconque(self):
        import tempfile
        import point_focal
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.jpg"
            r.Image.new("RGB", (1500, 1200), "gray").save(p)
            for rep, attendu in (({"parasite": True, "parle": True}, False), ({"parasite": False, "parle": False}, False), ({"parasite": False, "parle": True}, True), (None, True)):
                with mock.patch.object(point_focal, "_interroger", return_value=rep):
                    self.assertEqual(r.photo_juste(p, {"titre_fr": "Une trêve", "en_clair": ""}), attendu)


if __name__ == "__main__":
    unittest.main()
