import re
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import generate_post_edition as g
import lettre

CONTENU = {"h1": "Titre & suite", "question_text": "Que va-t-il se passer ?", "essentiel_box": ["a", "Les <strong>3 000</strong> faits.", "c", "d"],
           "delta_france": {"word": "neutre", "text": "x"},
           "cards": {"favorable": {"pct": "25", "h3": "A"}, "stable": {"pct": "50", "h3": "B"}, "degrade": {"pct": "25", "h3": "C"}}}


def fiche(i, titre, note=5):
    return {"id": i, "titre_fr": titre, "titre": titre, "en_clair": "Première phrase. Seconde phrase.", "note": note, "medias": []}


class Lettre(unittest.TestCase):
    def choisir(self, fiches, flux="", sujet=""):
        with mock.patch.object(lettre.a, "tete_du_jour", return_value=fiches), mock.patch("reseaux.des_24h", return_value=[]), \
                mock.patch("reseaux.parle_au_public", return_value=0):
            return [it["id"] for it in lettre.nouvelles({"genere_le": "2030-01-02", "jours": {}}, flux, sujet)]

    F = [fiche("un", "Le parlement japonais adopte son budget militaire"), fiche("deux", "Un séisme frappe la capitale chilienne"),
         fiche("trois", "La banque centrale turque relève ses taux"), fiche("faible", "Un maire amuse ses administrés", 2)]

    def test_importantes_seulement(self):
        self.assertEqual(self.choisir(self.F), ["un", "deux", "trois"])

    def test_jamais_deux_lettres_de_suite(self):
        flux = "<item>" + lettre._nouvelle(self.F[0]) + "</item>"
        self.assertEqual(self.choisir(self.F, flux), ["deux", "trois"])
        autre = [fiche("autre-id", self.F[0]["titre_fr"])] + self.F[1:]
        self.assertNotIn("autre-id", self.choisir(autre, flux))

    def test_pas_le_sujet_du_scenario(self):
        self.assertNotIn("deux", self.choisir(self.F, sujet="Un séisme frappe la capitale chilienne"))

    def test_une_panne_ne_bloque_pas(self):
        with mock.patch.object(lettre, "nouvelles", side_effect=RuntimeError):
            self.assertEqual(lettre.bloc_nouvelles("", "", {"x": 1}), "")

    def test_ordre_et_flux_valide(self):
        with mock.patch.object(lettre, "nouvelles", return_value=self.F[:2]):
            item = g.build_feed_item(CONTENU, "2030-01-02", 5, "https://x/i.png", 1)
        d = ET.fromstring(item).findtext("description")
        self.assertLess(d.index("La question posée"), d.index("Nos trois scénarios"))
        self.assertLess(d.index("Nos trois scénarios"), d.index("LES PRINCIPALES ACTUALITÉS"))
        self.assertIn("B</strong> (le plus probable)", d)
        self.assertNotIn("Seconde phrase", d)
        self.assertFalse(re.search(r" [?!:;%]", re.sub(r"<[^>]+>", "", d)))

    def test_egalite_sans_gagnant(self):
        c = dict(CONTENU, cards={k: {"pct": p, "h3": k} for k, p in (("favorable", "40"), ("stable", "40"), ("degrade", "20"))})
        with mock.patch.object(lettre, "bloc_nouvelles", return_value=""):
            self.assertNotIn("le plus probable", lettre.description(c, "l", 5, ""))


if __name__ == "__main__":
    unittest.main()
