import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reseaux as r  # noqa: E402


def item(i, titre="Titre", image="", n=3):
    return {"id": i, "titre": titre, "titre_fr": titre, "domaine": "international", "date": "2026-12-12", "note": n,
            "medias": ["A", "B"], "couverture_medias": 2, "en_clair": "Résumé court.", "image": image, "image_source": "Média"}


class PhotoGrandeTest(unittest.TestCase):
    def test_bbc_et_le_monde_passent_en_grande_taille(self):
        self.assertIn("/standard/1024/", r.photo_grande("https://ichef.bbci.co.uk/ace/standard/240/x/y.jpg"))
        self.assertIn("/1288/644/60/0/", r.photo_grande("https://img.lemde.fr/2026/12/12/90/0/2979/1489/644/322/60/0/a.jpg"))

    def test_autre_adresse_inchangee_et_vide_accepte(self):
        self.assertEqual(r.photo_grande("https://exemple.fr/a.jpg"), "https://exemple.fr/a.jpg")
        self.assertEqual(r.photo_grande(""), "")


class FluxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        r.DOSSIER = self.tmp / "img"
        r.FLUX = self.tmp / "feed.xml"
        r.ETAT = self.tmp / "etat.json"
        self.appels = []
        self._choix = r.diff.choix_du_jour
        r.diff.choix_du_jour = lambda donnees, nb, aujourdhui=None: list(donnees["jours"]["2026-12-12"])[:nb]
        self.addCleanup(lambda: setattr(r.diff, "choix_du_jour", self._choix))

        def faux(donnees, sortie, photo=None):
            self.appels.append((donnees["title"], photo))
            sortie.write_bytes(b"PNG")
        self.faux = faux
        self.donnees = {"genere_le": "2026-12-12", "jours": {"2026-12-12": [item("a", "Un"), item("b", "Deux")]}}

    def test_une_image_est_produite_meme_sans_photo(self):
        imgs = r.generer_images(self.donnees, self.faux)
        self.assertEqual(len(imgs), 2)
        self.assertTrue(all(p is None for _, p in self.appels))

    def test_une_image_deja_ecrite_n_est_pas_refaite(self):
        r.generer_images(self.donnees, self.faux)
        n = len(self.appels)
        r.generer_images(self.donnees, self.faux)
        self.assertEqual(len(self.appels), n)

    def test_une_actualite_deja_diffusee_un_jour_precedent_n_est_pas_reprise(self):
        etat = {"2026-12-11-a.jpg": {"id": "a", "jour": "2026-12-11", "vu": "2026-12-11T09:00:00+00:00"}}
        imgs = r.generer_images(self.donnees, self.faux, etat)
        self.assertEqual([it["id"] for _, it, _ in imgs], ["b"])

    def test_au_plus_cinq_par_jour_et_celles_du_matin_restent(self):
        self.donnees["jours"]["2026-12-12"] = [item(c) for c in "abcdefg"]
        etat = {"2026-12-12-a.jpg": {"id": "a", "jour": "2026-12-12", "vu": "2026-12-12T05:00:00+00:00"},
                "2026-12-12-b.jpg": {"id": "b", "jour": "2026-12-12", "vu": "2026-12-12T05:00:00+00:00"}}
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, etat)]
        self.assertEqual(ids, ["a", "b", "c", "d", "e"])

    def test_une_erreur_de_generation_ne_bloque_pas_les_autres(self):
        def casse(donnees, sortie, photo=None):
            if donnees["title"] == "Un":
                raise RuntimeError("Chromium absent")
            sortie.write_bytes(b"PNG")
        imgs = r.generer_images(self.donnees, casse)
        self.assertEqual([it["id"] for _, it, _ in imgs], ["b"])

    def test_date_d_entree_figee_et_flux_avec_enclosure(self):
        imgs = r.generer_images(self.donnees, self.faux)
        t1 = dt.datetime(2026, 12, 12, 8, 0, tzinfo=dt.timezone.utc)
        etat = r.mettre_a_jour_etat({}, imgs, t1)
        etat = r.mettre_a_jour_etat(etat, imgs, t1 + dt.timedelta(hours=5))
        self.assertTrue(all(e["vu"] == t1.isoformat() for e in etat.values()))
        xml = r.rendre_flux(etat, {"a": item("a", "Un"), "b": item("b", "Deux")})
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn('type="image/jpeg"', xml)
        self.assertIn("assets/social/actualite/2026-12-12-a.jpg", xml)

    def test_les_plus_recentes_en_premier(self):
        imgs = r.generer_images(self.donnees, self.faux)
        etat = {}
        for k, (jour, it, f) in enumerate(imgs):
            r.mettre_a_jour_etat(etat, [(jour, it, f)], dt.datetime(2026, 12, 12, 8 + k, tzinfo=dt.timezone.utc))
        xml = r.rendre_flux(etat, {"a": item("a", "Un"), "b": item("b", "Deux")})
        self.assertLess(xml.index("<title>Deux</title>"), xml.index("<title>Un</title>"))

    def test_une_actualite_renommee_reste_dans_le_flux(self):
        """12-13 décembre : la page a renommé des actualités après la création de leurs images ; les entrées ne disparaissent plus."""
        imgs = r.generer_images(self.donnees, self.faux)
        etat = r.mettre_a_jour_etat({}, imgs, dt.datetime(2026, 12, 12, 8, tzinfo=dt.timezone.utc))
        xml = r.rendre_flux(etat, {})          # plus aucune actualité sous les anciens identifiants
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn("<title>Un</title>", xml)


if __name__ == "__main__":
    unittest.main()
