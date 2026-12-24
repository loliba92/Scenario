import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import enrichir_banque as x


def fiche(nom, **k):
    return {"nom": nom, "largeur": 1600, "licence": "CC BY 4.0", "licence_url": "u", "auteur": "Photo: Jeanne Roy", "date": f"{dt.date.today().year}-02-01",
            "origine": "https://commons.wikimedia.org/wiki/File:" + nom, "image": "https://exemple/" + nom, **k}


class Enrichir(unittest.TestCase):
    def test_le_fichier_ne_nomme_que_la_personne(self):
        oui = ["Emmanuel Macron February 2025 (cropped).jpg", "Macron au Salon de l'agriculture.jpg"]
        non = ["Emmanuel Macron, Xi Jinping.jpg", "Macron and Merz.jpg", "Protest against Macron.jpg", "Isaac Herzog 2025.jpg", "Signature of Macron.jpg", "Macron banner on a building.jpg"]
        self.assertEqual([x.nom_seul(f, "Emmanuel Macron") for f in oui + non], [True] * 2 + [False] * 6)

    def test_plus_on_est_cite_plus_on_a_de_photos(self):
        self.assertEqual([x.droit(n) for n in (0, 4, 11, 44)], [2, 2, 4, 8])

    def test_licence_date_largeur(self):
        jour = dt.date.today()
        self.assertTrue(x.acceptable(fiche("a.jpg"), jour))
        for k in ({"licence": "Fair use"}, {"licence": "CC BY-NC 4.0"}, {"date": "2009"}, {"date": ""}, {"largeur": 500}, {"auteur": ""}):
            self.assertFalse(x.acceptable(fiche("a.jpg", **k), jour), k)
        self.assertEqual(x.credit(fiche("a.jpg")), "Jeanne Roy / CC BY 4.0")
        self.assertEqual(x.credit(fiche("a.jpg", licence="Public domain")), "Jeanne Roy")

    def test_un_mort_ou_une_page_douteuse_n_entre_pas(self):
        def wiki(titre, **claims):
            return lambda hote, p: ({"query": {"pages": [{"title": titre, "pageprops": {"wikibase_item": "Q1"}}]}} if "wikipedia" in hote else
                                    {"entities": {"Q1": {"claims": claims}}})
        humain = [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}]
        self.assertTrue(x.personne_vivante("Jean Dupont", wiki("Jean Dupont", P31=humain)))
        self.assertFalse(x.personne_vivante("Jean Dupont", wiki("Jean Dupont", P31=humain, P570=[{}])))
        self.assertFalse(x.personne_vivante("Jean Dupont", wiki("Affaire Dupont", P31=humain)))
        self.assertFalse(x.personne_vivante("La Chine", wiki("La Chine", P31=[])))

    def test_un_visage_seul_sinon_refus_et_un_site_sature_n_efface_rien(self):
        from PIL import Image
        tampon = io.BytesIO()
        Image.new("RGB", (1000, 800)).save(tampon, "JPEG")
        banque = {"Jean Dupont": {"type": "personne", "mots": ["Dupont"], "photos": []}}
        refus, ajoutees = {}, []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(x, "candidates", return_value=["a.jpg", "b.jpg"]), \
                mock.patch.object(x, "fiches", return_value=[fiche("a.jpg"), fiche("b.jpg")]), \
                mock.patch.object(x.point_focal, "nombre_de_visages", side_effect=[2, 1]):
            x.enrichir(banque, refus, [], Path(d), ajoutees, None, lambda u: tampon.getvalue())
            self.assertEqual([p.name for p in Path(d).iterdir()], ["jean-dupont-1.jpg"])
        self.assertEqual((ajoutees, list(refus)), (["b.jpg"], ["a.jpg"]))
        json.dumps(banque)

        def sature(*_):
            raise x.Sature("429")
        with self.assertRaises(x.Sature):
            x.enrichir({"Jean Dupont": {"type": "personne", "mots": ["Dupont"], "photos": []}}, {}, [], Path("/nonexistent"), [], sature)

    def test_la_meme_scene_n_entre_pas_deux_fois(self):
        from PIL import Image
        im = Image.radial_gradient("L").resize((900, 1200)).convert("RGB")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.jpg"
            im.resize((450, 600)).save(f)
            self.assertTrue(x.deja_vue(im, [f]))
            self.assertFalse(x.deja_vue(im.rotate(90).crop((0, 0, 300, 1200)), [f]))
            self.assertFalse(x.deja_vue(im, [Path(d) / "absente.jpg"]))


if __name__ == "__main__":
    unittest.main()
