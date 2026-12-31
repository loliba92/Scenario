import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import culture as c


MOTS = "violon tapis horloge manuscrit fresque tambour masque poterie bateau temple jardin danse".split()


def fiche(n, jour="2026-12-30", **plus):
    return {"id": f"n{n}", "titre_fr": f"{MOTS[n % 7].capitalize()} {MOTS[7 + n % 5]} {MOTS[(n * 3) % 11]}", "titre": "x", "en_clair": "Il était fermé depuis dix ans.", "domaine": "societe", "note": 1, "date": jour,
            "image": f"https://media.fr/{n}.jpg", "image_source": "RFI", "liens": [{"source": "RFI", "url": f"https://www.rfi.fr/{n}"}]} | plus


class TestCulture(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        p = mock.patch.object(c, "ETAT", Path(self.dossier.name) / "culture.json")
        p.start()
        self.addCleanup(p.stop)
        self.sures = mock.patch.object(c, "photos_sures", lambda: lambda it: True)
        self.sures.start()
        self.addCleanup(mock.patch.stopall)

    def noter(self, **interets):
        c.ETAT.write_text(json.dumps({i: {"interet": n, "lieu": "Irak", "theme": "Patrimoine"} if n else {"interet": 0} for i, n in interets.items()}))

    def test_chaque_nouvelle_n_est_jugee_qu_une_fois(self):
        donnees, demandes = {"genere_le": "2026-12-31", "jours": {"2026-12-30": [fiche(1), fiche(2), fiche(3, doublon_de="n1"), fiche(4, domaine="sport")]}}, []

        def appel(texte):
            demandes.append(re.findall(r"- id : (\w+)", texte))
            return {"items": [{"id": "n1", "interet": 4, "lieu": "Irak", "theme": "Patrimoine"}, {"id": "n2", "interet": 1}]}
        self.assertEqual(c.choisir(donnees, appel), 1)
        self.assertEqual(c.choisir(donnees, appel), 0)
        self.assertEqual(demandes, [["n1", "n2"]])

    def test_les_plus_marquantes_d_abord_et_des_rangees_completes(self):
        jours = {f"2026-12-{j}": [fiche(j * 10 + k, f"2026-12-{j}") for k in range(2)] for j in (28, 29, 30)}
        self.noter(n280=5, n281=3, n290=3, n291=4, n300=4, n301=3)
        ids = [it["id"] for it in c.retenues({"genere_le": "2026-12-31", "jours": jours})]
        self.assertEqual(ids, ["n300", "n280", "n291", "n301"])      # une récente ouvre, puis l'importance ; jamais de rangée incomplète

    def test_un_jour_deja_passe_ne_s_affiche_plus(self):
        self.noter(n1=5, n2=4)
        jours = {"2026-12-28": [fiche(1, "2026-12-28", titre_fr="Vendredi, le musée rouvre"), fiche(2, "2026-12-28")]}
        self.assertEqual([it["id"] for it in c.retenues({"genere_le": "2026-12-31", "jours": jours})], ["n2"])

    def test_une_photo_jamais_regardee_ne_s_affiche_pas(self):
        self.noter(n1=5)
        with mock.patch.object(c, "photos_sures", lambda: lambda it: False):
            self.assertEqual(c.retenues({"genere_le": "2026-12-31", "jours": {"2026-12-30": [fiche(1)]}}), [])

    def test_nos_decryptages_de_culture_et_de_societe_seulement(self):
        import decryptage_publication
        d = lambda nom, domaine, jour="2026-12-30": {"nom": nom, "domaine": domaine, "jour": jour}
        articles = [d("vieux", "Culture", "2026-12-20"), d("cinema", "Culture"), d("cuba", "Politique"), d("ecole", "Société")]
        with mock.patch.object(decryptage_publication, "index", lambda: articles):
            self.assertEqual([x["nom"] for x in c.decryptages({"genere_le": "2026-12-31"})], ["ecole", "cinema"])

    def test_la_vignette_floue_laisse_place_a_la_grande_photo(self):
        self.noter(n1=5)
        it = fiche(1, image="https://media.fr/432x243/filters:format(jpg)/1.jpg")
        c.agrandir({"genere_le": "2026-12-31", "jours": {"2026-12-30": [it]}}, lambda u: "https://media.fr/1500x843/1.jpg")
        self.assertEqual(it["image"], "https://media.fr/1500x843/1.jpg")

    def test_une_disparition_compte_quel_que_soit_son_domaine(self):
        mort = fiche(1, titre_fr="L'ancien président Jean Exemple est mort à 91 ans", domaine="politique-institutions")
        loi = fiche(2, domaine="politique-institutions")
        guerre = fiche(3, titre_fr="Soudan\u00a0: trois morts à la frontière", domaine="politique-institutions")
        self.assertEqual(c.candidates({"jours": {"2026-12-30": [mort, loi, guerre]}}), [mort])
        self.assertTrue(c.DISPARITION.search("Mort de Jean Exemple, champion de cyclisme"))

    def test_la_meme_nouvelle_chez_deux_medias(self):
        self.noter(n1=5, n2=4)
        jours = {"2026-12-30": [fiche(1, titre_fr="À Goma, un Père Noël redonne le sourire aux enfants"), fiche(2, titre_fr="Un Père Noël redonne le sourire aux enfants de Goma")]}
        self.assertEqual(len(c.retenues({"genere_le": "2026-12-31", "jours": jours})), 1)

    def test_jamais_deux_fois_la_meme_photo(self):
        self.noter(n1=5, n2=4)
        jours = {"2026-12-30": [fiche(1), fiche(2, image="https://media.fr/1.jpg")]}
        self.assertEqual(len(c.retenues({"genere_le": "2026-12-31", "jours": jours})), 1)


class Reperer(unittest.TestCase):
    SUJETS = [{"id": "c1", "titre": "Des souterrains de Rome ouvrent", "resume": "", "liens": ["https://a.fr/1"]}, {"id": "c2", "titre": "Palmarès", "resume": "", "liens": ["https://a.fr/2"]}]

    def test_deux_lectures_puis_seuls_les_sujets_connus(self):
        def appel(texte):
            if "CANDIDATES" in texte:
                self.assertNotIn("Palmarès", texte)
                return {"items": [{"id": "c1"}, {"id": "invente"}]}
            return {"items": [{"id": "c1", "interet": 5}, {"id": "c2", "interet": 0}]}
        self.assertEqual(c.reperer(self.SUJETS, appel), ["c1"])

    def test_une_panne_n_arrete_pas_la_veille(self):
        def panne(texte):
            raise OSError("coupure")
        self.assertEqual(c.reperer(self.SUJETS, panne), [])


if __name__ == "__main__":
    unittest.main()
