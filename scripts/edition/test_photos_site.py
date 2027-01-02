import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a
import photos_site as p


def fiche(i, image="", **k):
    return {"id": i, "titre": f"Titre {i}", "date": "2026-12-29", "image": image, "image_source": "Média", "liens": [{"source": "Autre", "url": f"https://autre.fr/{i}"}], **k}


class PhotosSiteTest(unittest.TestCase):
    def passer(self, fiches, voir, choisir=lambda t, exclues=(), decor=False, large=False: None, lire=lambda u: "", etat=None):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(a, "fiches_affichees", lambda _: fiches):
            f = Path(d) / "e.json"
            if etat:
                f.write_text(json.dumps(etat), encoding="utf-8")
            def regard(url, titre="", resume=""):
                r = voir(url)
                return {"texte": r, "accord": "ailleurs" not in url} if isinstance(r, bool) else r
            p.controler({"jours": {"2026-12-29": fiches}}, regard, lire, f, choisir, lambda *_: None)
            return json.loads(f.read_text(encoding="utf-8"))

    def test_photo_avec_du_texte_remplacee_par_la_phototheque(self):
        f = [fiche("a", "https://m.fr/bandeau.jpg"), fiche("b", "https://m.fr/nette.jpg")]
        etat = self.passer(f, lambda u: "bandeau" in u, lambda t, exclues=(), decor=False, large=False: (Path("cuba-1.jpg"), "Ana / Pexels"))
        self.assertEqual((f[0]["image"], f[0]["image_source"]), (a.PHOTOTHEQUE + "cuba-1.jpg", "Ana / Pexels"))
        self.assertEqual(f[1]["image"], "https://m.fr/nette.jpg")
        # passage suivant : la veille redonne la photo refusée ; même choix, sans regarder ni tirer une autre photo
        f[0]["image"] = "https://m.fr/bandeau.jpg"
        self.passer(f, mock.Mock(side_effect=AssertionError), mock.Mock(side_effect=AssertionError), etat=etat)
        self.assertEqual(f[0]["image"], a.PHOTOTHEQUE + "cuba-1.jpg")

    def test_une_nouvelle_mineure_n_a_pas_de_photo_et_ne_coute_rien(self):
        f = [fiche("a", "https://m.fr/a.jpg", note=2), fiche("b", "https://m.fr/b.jpg", note=3), fiche("c", "https://m.fr/c.jpg", note=1, choisie=True), fiche("d", "https://m.fr/d.jpg", note=2)]
        vues = []
        self.passer(f, lambda u: vues.append(u) or False, etat={"texte": {"https://m.fr/d.jpg": False}, "accord": {"d https://m.fr/d.jpg": True}})
        self.assertEqual(sorted(vues), ["https://m.fr/b.jpg", "https://m.fr/c.jpg"])
        self.assertEqual([bool(x.get("photo_tue")) for x in f], [True, False, False, False])        # une photo déjà acceptée reste
        f[0]["note"] = 4                                                                            # elle prend de l'importance
        self.passer(f, lambda u: vues.append(u) or False)
        self.assertIn("https://m.fr/a.jpg", vues)
        self.assertNotIn("photo_tue", f[0])

    def test_sinon_la_photo_d_un_autre_article_sinon_rien(self):
        f = [fiche("a", "https://m.fr/bandeau.jpg"), fiche("b", "https://m.fr/bandeau2.jpg")]
        self.passer(f, lambda u: "bandeau" in u, lire=lambda u: "https://autre.fr/nette.jpg" if u.endswith("a") else "https://autre.fr/bandeau3.jpg")
        self.assertEqual((f[0]["image"], f[0]["image_source"]), ("https://autre.fr/nette.jpg", "Autre"))
        self.assertNotIn("image", f[1])

    def test_dernier_recours_une_vue_du_pays_sauf_pour_des_morts(self):
        import banque_photos
        banque = {"Cuba": {"type": "theme", "mots": ["Cuba"], "photos": [{"fichier": f"cuba-{n}.jpg"} for n in (1, 2, 3)]}}
        titre = "Cuba : une manifestation après les frappes"
        self.assertIsNone(banque_photos.sujet_de(titre, banque))
        self.assertEqual(banque_photos.sujet_de(titre, banque, decor=True), "Cuba")
        choisir = lambda t, exclues=(), decor=False, large=False: (Path("cuba-1.jpg"), "x") if decor else None    # noqa: E731
        f = [fiche("a", titre_fr=titre), fiche("b", titre_fr="Une bousculade fait 21 morts à Cuba")]
        self.passer(f, lambda u: False, choisir)
        self.assertEqual(f[0]["image"], a.PHOTOTHEQUE + "cuba-1.jpg")
        self.assertFalse(f[1].get("image"))

    def test_la_personnalite_du_titre_passe_avant_le_lieu(self):
        """1er janvier 2027 : des soldats en Guyane au-dessus d'une phrase de Sébastien Lecornu."""
        absente = {"texte": False, "accord": False, "seule": True}
        f = [fiche("a", "https://m.fr/soldats.jpg"), fiche("b", "https://m.fr/soldats2.jpg")]
        etat = self.passer(f, lambda u: absente if "soldats" in u else False, lire=lambda u: "https://autre.fr/lecornu.jpg" if u.endswith("a") else "")
        self.assertEqual(f[0]["image"], "https://autre.fr/lecornu.jpg")
        self.assertEqual(f[1]["image"], "https://m.fr/soldats2.jpg")          # aucune photo de lui : celle du lieu reste, plutôt qu'un trou
        self.assertTrue(etat["accord"]["b https://m.fr/soldats2.jpg"])

    def test_la_position_du_visage_est_gardee_pour_le_cadrage(self):
        pf = p.point_focal
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pf, "CACHE", Path(d) / "c.json"), mock.patch.object(pf, "_memoire", {"https://m.fr/x.jpg": [78, 85, "auto"]}):
            self.passer([fiche("a", "https://m.fr/x.jpg"), fiche("b", "https://m.fr/y.jpg")], lambda u: {"texte": False, "accord": True, "point": (34, 30) if "x.jpg" in u else (None, 3)})
            self.assertEqual(json.loads(pf.CACHE.read_text()), {"https://m.fr/x.jpg": [34, 30, "modele"]})

    def test_sans_reponse_la_photo_reste(self):
        f = [fiche("a", "https://m.fr/x.jpg")]
        self.assertEqual(self.passer(f, lambda u: None)["texte"], {})
        self.assertEqual(f[0]["image"], "https://m.fr/x.jpg")

    def test_une_photo_sans_rapport_avec_le_titre_est_remplacee(self):
        """Donald Trump au-dessus d'une nouvelle du Bangladesh (30 décembre 2026) ; la même photo convient à une autre nouvelle."""
        f = [fiche("a", "https://m.fr/ailleurs.jpg"), fiche("b", "https://m.fr/nette.jpg")]
        etat = self.passer(f, lambda u: False, lire=lambda u: "https://autre.fr/bonne.jpg")
        self.assertEqual([x["image"] for x in f], ["https://autre.fr/bonne.jpg", "https://m.fr/nette.jpg"])
        self.assertIs(etat["accord"]["a https://m.fr/ailleurs.jpg"], False)
        f[0]["image"] = "https://m.fr/ailleurs.jpg"                       # la veille la redonne : écartée sans être regardée de nouveau
        self.passer(f, mock.Mock(side_effect=AssertionError), etat=etat)
        self.assertEqual(f[0]["image"], "https://autre.fr/bonne.jpg")

    def test_notre_phototheque_d_abord_seulement_si_elle_convient(self):
        def fiches():
            return [fiche("a", "https://m.fr/1.jpg"), fiche("b", "https://m.fr/2.jpg"), fiche("c", "https://m.fr/3.jpg", date="2026-12-28"),
                    fiche("d", "https://m.fr/4.jpg", titre_fr="Une explosion fait 21 morts à Paris")]
        choisir = lambda t, exclues=(), decor=False, large=False: next(((Path(n), "Ana") for n in ("x-1.jpg", "x-2.jpg") if n not in exclues), None)    # noqa: E731
        f, archives = fiches(), {}
        n = p.phototheque_dabord(f, "2026-12-29", archives, choisir, lambda c, titre, *_: titre == "Titre a", lambda *_: None)
        self.assertEqual(n, 1)
        self.assertEqual([x["image"] for x in f], [p.SITE + "assets/banque/x-1.jpg", "https://m.fr/2.jpg", "https://m.fr/3.jpg", "https://m.fr/4.jpg"])   # doute, veille, morts : photo du journal
        # la photo du journal revient au passage suivant : même réponse, sans redemander
        f = fiches()
        p.phototheque_dabord(f, "2026-12-29", archives, choisir, mock.Mock(side_effect=AssertionError), lambda *_: None)
        self.assertEqual(f[0]["image"], p.SITE + "assets/banque/x-1.jpg")
        # sans réponse du modèle : photo du journal, et la question sera reposée
        f, archives = fiches(), {}
        p.phototheque_dabord(f, "2026-12-29", archives, choisir, lambda *_: None, lambda *_: None)
        self.assertEqual((f[0]["image"], archives), ("https://m.fr/1.jpg", {}))

    def test_une_photo_laide_ou_mal_cadree_laisse_la_place_a_celle_du_journal(self):
        """Demande du propriétaire, 30 décembre 2026 : jugée telle que le lecteur la verra ; un défaut, et la photo du journal reste."""
        import banque_photos as b
        self.assertEqual(b.defaut_de_qualite(b.DOSSIER / "elon-musk-2.jpg"), "")
        self.assertEqual(b.defaut_de_qualite(b.DOSSIER / "donald-trump-3.jpg"), "tête coupée")
        with mock.patch.object(p.point_focal, "archive_sure", side_effect=AssertionError):        # défaut mesurable : aucun regard payé
            self.assertIs(p.juger_archive(b.DOSSIER / "donald-trump-3.jpg", "Donald Trump parle"), False)
        for reponse, attendu in (({"sur": True, "beau": True}, True), ({"sur": True, "beau": False}, False), ({"sur": False, "beau": True}, False), ({}, None)):
            with mock.patch.object(p.point_focal, "_interroger", return_value=reponse):
                self.assertIs(p.juger_archive(b.DOSSIER / "elon-musk-2.jpg", "Elon Musk parle"), attendu)

    def test_un_ancien_choix_refuse_depuis_ne_revient_pas(self):
        """Le chancelier allemand restait au-dessus d'une manifestation à Cuba : refusé, puis repris dans les anciens choix (30 décembre 2026)."""
        url = "https://m.fr/ailleurs.jpg"
        f = [fiche("a", url)]
        etat = {"texte": {url: False}, "accord": {"a " + url: False}, "choix": {"a": {"image": url, "image_source": "M", "titre": f[0]["titre"]}}}
        self.passer(f, lambda u: False, etat=etat, lire=lambda u: "")
        self.assertNotEqual(f[0].get("image"), url)

    def test_un_portrait_trop_serre_ne_va_pas_dans_un_cadre_large(self):
        import banque_photos
        self.assertFalse(banque_photos.tient_en_large(banque_photos.DOSSIER / "sheikh-hasina-1.jpg"))
        with tempfile.TemporaryDirectory() as d:
            u = Path(d) / "u.json"
            self.assertIsNone(banque_photos.choisir("Sheikh Hasina revient", usage=u, large=True))
            self.assertTrue(banque_photos.choisir("Sheikh Hasina revient", usage=u))           # réseaux : image en hauteur, la tête tient

    def test_deux_fiches_jamais_la_meme_photo(self):
        f = [fiche("a", "https://m.fr/1.jpg"), fiche("b", "https://m.fr/2.jpg")]
        self.passer(f, lambda u: True, lambda t, exclues=(), decor=False, large=False: next(((Path(n), "x") for n in ("1.jpg", "2.jpg") if n not in exclues), None))
        self.assertNotEqual(f[0]["image"], f[1]["image"])

    def test_le_controle_fixe_garde_la_phototheque(self):
        d = {"genere_le": "2026-12-29", "jours": {"2026-12-29": [fiche("a", a.PHOTOTHEQUE + "cuba-1.jpg", medias=["Autre"])]}}
        a.controle_fixe(d, lambda *_: None)
        self.assertIn("image", d["jours"]["2026-12-29"][0])


if __name__ == "__main__":
    unittest.main()
