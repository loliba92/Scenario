import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import envoi_buffer as b  # noqa: E402


class FauxBuffer:
    def __init__(self):
        self.partis = []

    def canaux(self):
        return "org", {"facebook": "f", "threads": "t", "instagram": "i"}

    def envoyer_image(self, org, fichier):
        return fichier.name

    def programmer(self, canal, reseau, texte, ids, quand):
        self.partis.append((reseau, quand))
        return f"{reseau}-1"


class EnvoiTest(unittest.TestCase):
    MATIN = dt.datetime(2026, 12, 24, 6, 5, tzinfo=dt.timezone.utc)      # 7 h 05 à Paris

    def entree(self, guid, quand):
        image = next(Path(b.ROOT, "assets", "social", "meteo").glob("*.jpg")).relative_to(b.ROOT).as_posix()
        return {"guid": guid, "titre": "Titre", "lien": "https://lesscenarios.fr/x", "texte": "Phrase. " * 100,
                "categorie": "Économie", "quand": quand, "image": b.SITE + image}

    def test_une_heure_chacune_et_jamais_deux_fois(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        liste = [self.entree("a", self.MATIN), self.entree("b", self.MATIN)]
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN), 6)
        self.assertEqual(sorted({q for _, q in faux.partis}), ["2026-12-24T08:00:00Z", "2026-12-24T09:00:00Z"])
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN), 0)

    def test_rien_d_avant_l_activation_ni_apres_la_derniere_heure(self):
        self.assertEqual(b.envoyer({}, [self.entree("a", self.MATIN - dt.timedelta(hours=1))], FauxBuffer(), self.MATIN), 0)
        self.assertIsNone(b.prochaine_heure(dt.datetime(2026, 12, 24, 21, 30, tzinfo=dt.timezone.utc), set()))

    def test_un_reseau_deconnecte_ne_prend_pas_toutes_les_heures(self):
        class Sans(FauxBuffer):
            def canaux(self):
                return "org", {"facebook": "f", "instagram": "i"}
        etat, faux = {"depuis": self.MATIN.isoformat()}, Sans()
        b.envoyer(etat, [self.entree("a", self.MATIN)], faux, self.MATIN)
        heure = etat["envois"]["a"]["quand"]
        self.assertEqual(b.envoyer(etat, [self.entree("a", self.MATIN)], faux, self.MATIN + dt.timedelta(hours=5)), 0)
        self.assertEqual(etat["envois"]["a"]["quand"], heure)
        self.assertIn("threads", etat["erreurs"][0])

    def test_longueur_des_textes(self):
        e = self.entree("a", self.MATIN)
        for reseau, maxi in b.LIMITES.items():
            self.assertLessEqual(len(b.message(e, reseau)), maxi)


if __name__ == "__main__":
    unittest.main()
