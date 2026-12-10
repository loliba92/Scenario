import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climat as c  # noqa: E402


def fiche(i, medias=10, effet=None, portee=None, **kw):
    it = {"id": f"f{i}", "titre": f"Sujet numéro {i}", "titre_fr": f"Sujet numéro {i}", "en_clair": "Un résumé.", "medias": ["m"] * medias, **kw}
    if effet is not None:
        it["climat"] = {"effet": effet, "portee": portee if portee is not None else 2, "facteur": "x"}
    return it


class ScoreTest(unittest.TestCase):
    def test_etiquettes_aux_seuils(self):
        self.assertEqual([c.etiquette(s) for s in (0, 39, 40, 60, 61, 100)],
                         ["Prudence", "Prudence", "Neutre", "Neutre", "Appétit pour le risque", "Appétit pour le risque"])

    def test_tension_donne_un_score_bas_et_apaisement_un_score_haut(self):
        bas = c.calculer([fiche(i, effet=-2) for i in range(6)])
        haut = c.calculer([fiche(i, effet=2) for i in range(6)])
        self.assertEqual((bas["score"], bas["etiquette"]), (0, "Prudence"))
        self.assertEqual((haut["score"], haut["etiquette"]), (100, "Appétit pour le risque"))

    def test_les_sujets_sans_lien_avec_les_marches_ne_comptent_pas(self):
        fiches = [fiche(i, effet=-2) for i in range(5)] + [fiche(9, effet=2, portee=0, medias=25)]
        self.assertEqual(c.calculer(fiches)["score"], 0)

    def test_pondere_par_le_nombre_de_medias(self):
        fiches = [fiche(i, effet=0, medias=1) for i in range(5)] + [fiche(9, effet=-2, medias=25)]
        self.assertLess(c.calculer(fiches)["score"], 25)

    def test_trop_peu_de_sujets_pas_de_score(self):
        self.assertIsNone(c.calculer([fiche(i, effet=-2) for i in range(c.MIN_FICHES - 1)]))

    def test_doublons_et_fiches_ecartees_ignores(self):
        fiches = [fiche(i, effet=-2) for i in range(4)] + [fiche(8, effet=2, doublon_de="f0"), fiche(9, effet=2, incoherent="x")]
        self.assertIsNone(c.calculer(fiches))

    def test_facteurs_les_plus_lourds_d_abord(self):
        fiches = [fiche(i, effet=-1, medias=2) for i in range(5)] + [fiche(9, effet=-2, medias=25)]
        self.assertEqual(c.calculer(fiches)["facteurs"][0]["id"], "f9")


class JugementTest(unittest.TestCase):
    def test_juge_une_seule_fois_et_borne_les_valeurs(self):
        fiches = [fiche(1), fiche(2, effet=1)]
        appels = []

        def appel(p):
            appels.append(p)
            return {"fiches": [{"n": 1, "effet": 7, "portee": -3, "facteur": "guerre"}, {"n": 9, "effet": 1, "portee": 1}, {"n": 2, "effet": "x"}]}
        self.assertEqual(c.juger(fiches, appel=appel, journal=lambda *_: None), 1)
        self.assertEqual(fiches[0]["climat"], {"effet": 2, "portee": 0, "facteur": "guerre"})
        self.assertEqual(c.juger(fiches, appel=appel, journal=lambda *_: None), 0)      # la fiche 2 avait déjà un jugement
        self.assertEqual(len(appels), 1)

    def test_erreur_du_modele_ne_bloque_pas(self):
        def appel(_p):
            raise RuntimeError("panne")
        self.assertEqual(c.juger([fiche(1)], appel=appel, journal=lambda *_: None), 0)


class HistoriqueTest(unittest.TestCase):
    def test_enregistre_le_score_et_la_variation(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            for jour, effet in (("2026-12-09", 0), ("2026-12-10", -2)):
                don = {"genere_le": jour, "jours": {jour: [fiche(i, effet=effet) for i in range(6)]}}
                res = c.mettre_a_jour(don, appel=lambda p: {"fiches": []}, journal=lambda *_: None, chemin=chemin)
            self.assertEqual(res["score"], 0)
            self.assertEqual(res["variation"], -50)
            self.assertEqual(sorted(c.charger(chemin)["jours"]), ["2026-12-09", "2026-12-10"])

    def test_sans_assez_de_sujets_rien_n_est_ecrit(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            don = {"genere_le": "2026-12-10", "jours": {"2026-12-10": [fiche(1, effet=-2)]}}
            self.assertIsNone(c.mettre_a_jour(don, appel=lambda p: {"fiches": []}, journal=lambda *_: None, chemin=chemin))
            self.assertFalse(chemin.exists())


class AffichageTest(unittest.TestCase):
    HISTO = {"version": 1, "jours": {"2026-12-10": {"score": 34, "etiquette": "Prudence", "nb": 12, "variation": -6,
                                                   "facteurs": [{"id": "a", "titre": "Conflit & sanctions", "effet": -2, "facteur": "x"}]}}}

    def test_bloc_page(self):
        h = c.bloc_html(self.HISTO)
        self.assertIn('id="climat"', h)
        self.assertIn("<b>34</b>", h)
        self.assertIn("Prudence", h)
        self.assertIn("risk off", h)
        self.assertIn("−6 depuis la veille", h)
        self.assertIn("Conflit &amp; sanctions", h)
        self.assertIn("pas un conseil d&#x27;investissement", h)
        self.assertIn('style="left:34%"', h)

    def test_sans_score_rien_n_est_affiche(self):
        self.assertEqual(c.bloc_html({"version": 1, "jours": {}}), "")
        self.assertEqual(c.ligne_accueil({"version": 1, "jours": {}}), "")

    def test_ligne_accueil_avec_libelle(self):
        h = c.ligne_accueil(self.HISTO)
        self.assertIn("Climat des nouvelles", h)
        self.assertIn("34/100", h)
        self.assertIn('href="actualite.html#climat"', h)


if __name__ == "__main__":
    unittest.main()
