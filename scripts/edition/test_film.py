"""Contrôles du film du dimanche : aucun ne doit laisser passer un doute."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
try:
    import film
except ModuleNotFoundError as err:          # Pillow ou OpenCV absents de ce poste
    raise unittest.SkipTest(str(err)) from None

JOUR = dt.date(2027, 1, 3)
SUJETS = [{"id": "a", "faits": "Le musée de Mossoul va rouvrir."}, {"id": "b", "faits": "Un chœur chante à Lyon."}]
X = lambda i, v, l: {"id": i, "verbe": v, "lieu": "Irak", "legende": l}


class Film(unittest.TestCase):
    def test_defauts_vus_sans_modele(self):
        bon = X("a", "Réparer", "Le musée de Mossoul va bientôt rouvrir")
        self.assertEqual(film.defaut(bon, JOUR, set()), "")
        self.assertTrue(film.defaut(bon | {"verbe": "Restaurer"}, JOUR, {film.GESTES["réparer"]}))
        self.assertTrue(film.defaut(bon | {"verbe": "Le musée"}, JOUR, set()))
        self.assertTrue(film.defaut(bon | {"legende": "x" * 106}, JOUR, set()))
        self.assertTrue(film.defaut(bon | {"lieu": ""}, JOUR, set()))

    def test_une_legende_refusee_deux_fois_ou_non_verifiee_disparait(self):
        ecrit = {"items": [X("a", "réparer", "Le musée de Mossoul a déjà rouvert ses portes."), X("b", "Chanter", "Un chœur chante dans les rues de Lyon"), X("z", "Rêver", "Une nouvelle inventée par le modèle")]}
        demandes = []

        def appel(texte):
            demandes.append(texte)
            return ecrit
        avis = lambda texte: {"items": [{"id": "a", "ok": False, "pourquoi": "« va rouvrir »"}, {"id": "b", "ok": True}]}
        self.assertEqual([s["verbe"] for s in film.ecrire(SUJETS, JOUR, appel, avis)], ["Chanter"])
        self.assertEqual(len(demandes), 2)
        self.assertIn("FAUTE : « va rouvrir »", demandes[1])
        self.assertEqual(film.ecrire(SUJETS, JOUR, appel, lambda t: None), [])          # le contrôle ne répond pas : rien ne passe

    def test_la_tete_reste_entiere_du_debut_a_la_fin(self):
        im = film.np.zeros((800, 1200, 3), film.np.uint8)
        im[200:240] = 255          # le haut de la tête, à 25 % de la hauteur
        for u in (0, 1):
            self.assertTrue((film.cadrer(im, [50, 60, 25, 70], u).max(axis=(1, 2)) > 200).any())
        self.assertEqual(film.cadrer(im, [50, 60], .5).shape, (film.PHOTO, film.L, 3))

    def test_article_lu_sans_les_menus(self):
        page = "<nav><p>" + "Menu " * 30 + ".</p></nav><p>Accueil</p><p>Des experts assemblent depuis sept ans les milliers de fragments d'un lion de <b>3 000</b> ans, au musée.</p>"
        self.assertEqual(film.lire_article(page), "Des experts assemblent depuis sept ans les milliers de fragments d'un lion de 3 000 ans, au musée.")

    def test_texte_de_la_publication(self):
        f = film.fiche_reseaux({"jour": "2027-01-03", "musique": "M", "sujets": [{"verbe": v, "credit": "Le Monde"} for v in ("Croire", "Bâtir", "Rêver", "Aimer", "Chanter")]})
        self.assertEqual((f["id"], f["texte"].split("\n")[0]), ("film-2027-01-03", "La semaine en cinq verbes\u00a0: croire, bâtir, rêver, aimer et chanter."))


class Reserve(unittest.TestCase):
    def test_chaque_verbe_a_un_seul_geste_et_chaque_musique_ses_reperes(self):
        verbes = [v.lower() for g in film.DECOR["gestes"] for v in g["verbes"]]
        self.assertEqual(len(verbes), len(set(verbes)))
        for m in [film.DECOR["musique_film"], *film.DECOR["musiques"]]:
            self.assertTrue((film.FILMS / m["fichier"]).is_file())
            self.assertEqual(len(m["coupes"]), 2 * film.MAXIMUM + 1)
            self.assertEqual(m["coupes"], sorted(m["coupes"]))


if __name__ == "__main__":
    unittest.main()
