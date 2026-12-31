"""Le contrôle des dates par le calendrier (dates_texte.py). Les phrases en faute sont de vraies phrases parues."""
import datetime as dt
import unittest
from unittest import mock

import actualite as a
import dates_texte as d
import reseaux as r

VEILLE = dt.date(2026, 12, 31)


class DatesTexte(unittest.TestCase):
    def test_fautes(self):
        for jour, texte in [(VEILLE, "Cette taxe, en vigueur depuis le 1er janvier, vise les fournisseurs étrangers."),
                            (VEILLE, "La loi est entrée en vigueur le 1er janvier 2027."),
                            (dt.date(2026, 12, 27), "Il y tiendra son premier meeting de campagne ce samedi 26 décembre."),
                            (VEILLE, "Le procès est prévu le 12 décembre."),
                            (VEILLE, "La grève commence jeudi 1er janvier."),
                            (VEILLE, "Il reviendra le 31 novembre.")]:
            self.assertEqual(len(d.defauts(texte, jour)), 1, texte)

    def test_phrases_justes(self):
        for texte in ["Cette taxe, applicable dès vendredi 1er janvier, vise les fournisseurs.", "Le site est fermé depuis le 24 décembre.",
                      "Le concert, qui était prévu le 24 décembre, est annulé.", "L'audition aura lieu le 9 février.", "Ce mercredi 30 décembre, la juge a tranché.",
                      "Une trêve de Noël est entrée en vigueur le 24 décembre.", "Deux sorties, dont une prévue le 24 décembre.", ""]:
            self.assertEqual(d.defauts(texte, VEILLE), [], texte)

    def test_une_nouvelle_en_faute_ne_part_pas(self):
        f = lambda i, texte: {"id": i, "titre": "Trump taxe le cuivre importé", "titre_fr": "Trump taxe le cuivre importé", "en_clair": texte, "note": 5, "liens": []}
        lot = [f("a", "Elle est en vigueur depuis le 1er janvier."), f("b", "Elle s'appliquera le 1er janvier.")]
        with mock.patch.object(d, "aujourdhui", return_value=VEILLE), mock.patch.object(r.diff, "choix_du_jour", return_value=lot), \
                mock.patch.object(r, "des_24h", return_value=[]), mock.patch.object(r, "importante", return_value=True), mock.patch.object(r, "fiche_principale", return_value={}):
            self.assertEqual([x["id"] for x in r.importantes({}, {})], ["b"])

    def test_l_explication_est_redemandee(self):
        it = {"titre": "Trump taxe le cuivre", "en_clair": "Elle est en vigueur depuis le 1er janvier.", "titre_fr": "Trump taxe le cuivre", "liens": []}
        with mock.patch.object(d, "aujourdhui", return_value=VEILLE):
            self.assertIn("pas encore arrivé", a._defaut_fixe(it))


if __name__ == "__main__":
    unittest.main()
