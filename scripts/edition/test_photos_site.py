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
    def passer(self, fiches, voir, choisir=lambda t, exclues=(), decor=False: None, lire=lambda u: "", etat=None):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(a, "fiches_affichees", lambda _: fiches):
            f = Path(d) / "e.json"
            if etat:
                f.write_text(json.dumps(etat), encoding="utf-8")
            p.controler({"jours": {"2026-12-29": fiches}}, voir, lire, f, choisir, lambda *_: None)
            return json.loads(f.read_text(encoding="utf-8"))

    def test_photo_avec_du_texte_remplacee_par_la_phototheque(self):
        f = [fiche("a", "https://m.fr/bandeau.jpg"), fiche("b", "https://m.fr/nette.jpg")]
        etat = self.passer(f, lambda u: "bandeau" in u, lambda t, exclues=(), decor=False: (Path("cuba-1.jpg"), "Ana / Pexels"))
        self.assertEqual((f[0]["image"], f[0]["image_source"]), (a.PHOTOTHEQUE + "cuba-1.jpg", "Ana / Pexels"))
        self.assertEqual(f[1]["image"], "https://m.fr/nette.jpg")
        # passage suivant : la veille redonne la photo refusée ; même choix, sans regarder ni tirer une autre photo
        f[0]["image"] = "https://m.fr/bandeau.jpg"
        self.passer(f, mock.Mock(side_effect=AssertionError), mock.Mock(side_effect=AssertionError), etat=etat)
        self.assertEqual(f[0]["image"], a.PHOTOTHEQUE + "cuba-1.jpg")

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
        choisir = lambda t, exclues=(), decor=False: (Path("cuba-1.jpg"), "x") if decor else None    # noqa: E731
        f = [fiche("a", titre_fr=titre), fiche("b", titre_fr="Une bousculade fait 21 morts à Cuba")]
        self.passer(f, lambda u: False, choisir)
        self.assertEqual(f[0]["image"], a.PHOTOTHEQUE + "cuba-1.jpg")
        self.assertFalse(f[1].get("image"))

    def test_sans_reponse_la_photo_reste(self):
        f = [fiche("a", "https://m.fr/x.jpg")]
        self.assertEqual(self.passer(f, lambda u: None)["texte"], {})
        self.assertEqual(f[0]["image"], "https://m.fr/x.jpg")

    def test_deux_fiches_jamais_la_meme_photo(self):
        f = [fiche("a", "https://m.fr/1.jpg"), fiche("b", "https://m.fr/2.jpg")]
        self.passer(f, lambda u: True, lambda t, exclues=(), decor=False: next(((Path(n), "x") for n in ("1.jpg", "2.jpg") if n not in exclues), None))
        self.assertNotEqual(f[0]["image"], f[1]["image"])

    def test_le_controle_fixe_garde_la_phototheque(self):
        d = {"genere_le": "2026-12-29", "jours": {"2026-12-29": [fiche("a", a.PHOTOTHEQUE + "cuba-1.jpg", medias=["Autre"])]}}
        a.controle_fixe(d, lambda *_: None)
        self.assertIn("image", d["jours"]["2026-12-29"][0])


if __name__ == "__main__":
    unittest.main()
