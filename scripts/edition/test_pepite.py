import unittest
from unittest import mock

import pepite

ART = "Selon Eurostat, l'UE a versé à la Russie environ 201 milliards d'euros pour des combustibles fossiles depuis 2022."
T, X = "L'Europe a payé 201 milliards d'euros à la Russie depuis 2022", "C'est sa facture de gaz, de pétrole et de charbon, selon Eurostat."


class Pepite(unittest.TestCase):
    def chercher(self, reponse, avis={"juste": True, "etonnant": True}, etat={}):
        it = {"id": "gaz", "titre_fr": "L'Union européenne interdit le gaz russe", "en_clair": ""}
        with mock.patch.object(pepite.une, "la_une", return_value=[it]):
            return pepite.chercher({}, etat, ecrire=lambda p: {"pepites": [reponse]}, controle=lambda p: avis, lire=lambda i: ART)

    def test_une_pepite_prouvee_et_relue(self):
        self.assertEqual(self.chercher({"n": 1, "titre": T, "texte": X, "preuve": ART})[1], T)

    def test_refusee_sans_preuve_chiffre_invente_ou_relecture(self):
        self.assertIsNone(self.chercher({"n": 1, "titre": T, "texte": X, "preuve": "Une phrase qui ne figure nulle part dans cet article."}))
        self.assertIsNone(self.chercher({"n": 1, "titre": T.replace("201", "301"), "texte": X, "preuve": ART}))
        self.assertIsNone(self.chercher({"n": 1, "titre": T, "texte": X, "preuve": ART}, avis={"juste": True, "etonnant": False}))

    def test_jamais_deux_fois_la_meme_nouvelle_et_threads_seul(self):
        self.assertIsNone(self.chercher({"n": 1, "titre": T, "texte": X, "preuve": ART}, etat={"a.jpg": {"id": "pepite-gaz"}}))
        e = pepite.entree({"id": "gaz"}, T, X, "", "2027-01-02", "midi", __import__("datetime").datetime(2027, 1, 2, 12))
        self.assertEqual((e["reseaux"], "rang" in e), (["threads"], False))


if __name__ == "__main__":
    unittest.main()
