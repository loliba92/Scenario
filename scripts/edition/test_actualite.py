import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402

ARCHIVES = [{"date": "2026-12-02", "domaine": "Politique", "titre": "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ?", "question": ""}]
PROCHAINS = [{"date": "2026-12-09", "section": "actualite_francaise", "titre": "La présidentielle 2027 peut-elle changer de date à cause du 1er-Mai ?"}]


def cand(id_, titre="Le budget est adopté par les députés en France", medias=("Le Monde", "France Info"), score=70,
         domaine="france", decision="écarté", motif="porte 2 : fait divers", dossier=None, rang=1):
    return {"id": id_, "rang": rang, "titre_brut": titre, "medias": list(medias), "domaine": domaine,
            "decision": decision, "motif": motif, "score": {"total": score}, "dossier": dossier or {},
            "articles": [{"source": "Le Monde — international", "titre": titre, "lien": f"https://exemple.fr/{id_}"}],
            "date_la_plus_recente": "2026-12-06T03:30:04+00:00"}


def veille(jour="2026-12-06", candidats=(), prochains=PROCHAINS, deja=()):
    return {"genere_le": jour, "sources": {"articles_lus": 1234}, "candidats": list(candidats),
            "prochains_sujets": list(prochains), "deja_traites": list(deja)}


class CouvertureTest(unittest.TestCase):
    def test_retenu_prevu_a_son_jour(self):
        c = cand("sc", decision="ajouté", motif="", dossier={"accroche": PROCHAINS[0]["titre"]})
        r = a.couverture(c, PROCHAINS, ARCHIVES)
        self.assertEqual((r["etat"], r["date"]), ("prevu", "2026-12-09"))

    def test_doublon_d_une_edition_publiee_donne_traite(self):
        c = cand("x", motif="porte 4 : doublon de « Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ? »")
        r = a.couverture(c, PROCHAINS, ARCHIVES)
        self.assertEqual((r["etat"], r["date"]), ("traite", "2026-12-02"))

    def test_doublon_d_un_sujet_en_file_sans_jour(self):
        c = cand("x", motif="porte 4 : doublon de « Ligue 1 : le foot français peut-il survivre à l'effondrement de ses droits TV ? »")
        self.assertEqual(a.couverture(c, PROCHAINS, ARCHIVES)["etat"], "file")

    def test_autres_ecarts_donnent_pas_de_scenario(self):
        for motif, raison in (("porte 1 : 1 média seulement", "media"), ("porte 2 : fait", "fait"),
                              ("porte 5 : thème « x » déjà présent", "theme"), ("porte 6 : section pleine", "stock")):
            r = a.couverture(cand("x", motif=motif), PROCHAINS, ARCHIVES)
            self.assertEqual((r["etat"], r["raison"]), ("non", raison))

    def test_prevu_dont_le_jour_est_passe_devient_publie(self):
        item = {"couverture": {"etat": "prevu", "date": "2026-12-09", "titre": "x"}}
        self.assertEqual(a.verdict(item, dt.date(2026, 12, 8))["etat"], "prevu")
        self.assertEqual(a.verdict(item, dt.date(2026, 12, 10))["etat"], "traite")


class HistoriqueTest(unittest.TestCase):
    def test_tout_ce_qui_est_detecte_est_garde(self):
        v = veille(candidats=[cand("fr"), cand("en", "Highway tunnel fire in China kills 26", rang=2),
                              cand("seul", medias=("Le Monde",), motif="porte 1 : 1 média seulement", rang=3)])
        ids = [i["id"] for i in a.fusionner({}, v, ARCHIVES)["jours"]["2026-12-06"]]
        self.assertEqual(ids, ["fr", "en", "seul"])

    def test_deja_traites_ajoutes_avec_la_date_de_l_edition(self):
        v = veille(deja=[{"titre_brut": "Réforme du lycée : le chantier traîne", "edition_existante": "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ?"}])
        items = a.fusionner({}, v, ARCHIVES)["jours"]["2026-12-06"]
        self.assertEqual(items[0]["couverture"]["date"], "2026-12-02")

    def test_idempotent_et_conserve_les_explications(self):
        d1 = a.fusionner({}, veille(candidats=[cand("fr")]), ARCHIVES)
        d1["jours"]["2026-12-06"][0]["en_clair"] = "Deux phrases d'explication déjà obtenues et relues."
        d2 = a.fusionner(d1, veille(candidats=[cand("fr")]), ARCHIVES)
        self.assertEqual(d2["jours"]["2026-12-06"][0]["en_clair"], "Deux phrases d'explication déjà obtenues et relues.")

    def test_sujet_deja_vu_un_autre_jour_pas_repete(self):
        d = a.fusionner(a.fusionner({}, veille("2026-12-05", [cand("fr")]), ARCHIVES),
                        veille("2026-12-06", [cand("fr"), cand("neuf", rang=2)]), ARCHIVES)
        self.assertEqual([i["id"] for i in d["jours"]["2026-12-06"]], ["neuf"])

    def test_garde_sept_jours(self):
        d = {}
        for n in range(1, 10):
            d = a.fusionner(d, veille(f"2026-12-{n:02d}", [cand(f"s{n}")]), ARCHIVES)
        self.assertEqual(len(d["jours"]), a.JOURS_CONSERVES)
        self.assertNotIn("2026-12-01", d["jours"])


class ExplicationsTest(unittest.TestCase):
    CLAIR = "Le texte est adopté par les députés après un long débat. Il reste à voir comment le Sénat l'examinera."

    def donnees(self):
        return a.fusionner({}, veille(candidats=[cand("fr")]), ARCHIVES)

    def fausses(self, ok=True, probleme=""):
        appels = {"ecriture": 0, "verif": 0}

        def appel(prompt):
            appels["ecriture"] += 1
            return {"items": [{"id": "fr", "titre": "Le budget adopté par les députés", "en_clair": self.CLAIR}]}

        def verif(prompt):
            appels["verif"] += 1
            return {"items": [{"id": "fr", "ok": ok, "probleme": probleme}]}
        return appel, verif, appels

    def test_explication_confirmee_publiee(self):
        d = self.donnees(); appel, verif, _ = self.fausses(True)
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 1)
        self.assertEqual(d["jours"]["2026-12-06"][0]["en_clair"], self.CLAIR)

    def test_non_confirmee_jamais_publiee_apres_un_nouvel_essai(self):
        d = self.donnees(); appel, verif, appels = self.fausses(False, "« depuis des années » absent des titres")
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 0)
        self.assertNotIn("en_clair", d["jours"]["2026-12-06"][0])
        self.assertEqual(appels["ecriture"], 2)   # un seul nouvel essai

    def test_sans_cle_rien_n_est_ecrit(self):
        import os
        d = self.donnees()
        ancien = os.environ.pop("OPENROUTER_API_KEY", None)
        try:
            self.assertEqual(a.expliquer(d, journal=lambda *_: None), 0)
        finally:
            if ancien:
                os.environ["OPENROUTER_API_KEY"] = ancien

    def test_echec_du_modele_ne_leve_pas(self):
        d = self.donnees()

        def casse(prompt):
            raise RuntimeError("panne")
        self.assertEqual(a.expliquer(d, casse, casse, journal=lambda *_: None), 0)

    def test_explication_trop_courte_refusee(self):
        self.assertFalse(a.explication_valide({"titre": "Un titre assez long pour passer", "en_clair": "Trop court."}))


class RenduTest(unittest.TestCase):
    def donnees(self):
        v = veille(candidats=[cand("fr", 'Le <script>alert(1)</script> budget "adopté" : et après ?'),
                              cand("sc", "Retailleau saisit le Conseil constitutionnel", decision="ajouté", motif="",
                                   dossier={"accroche": PROCHAINS[0]["titre"]}, rang=2)])
        d = a.fusionner({}, v, ARCHIVES)
        d["jours"]["2026-12-06"][0]["en_clair"] = "Un test d'explication assez long pour être affiché."
        return d

    def test_html_echappe(self):
        page = a.rendre_page(self.donnees())
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("{{", page)

    def test_drapeaux_et_blocs(self):
        page = a.rendre_page(self.donnees())
        for attendu in ("Scénario prévu le mercredi 9 décembre", "Pas de scénario prévu", "Prochainement dans Scénario",
                        "Un test d&#x27;explication", 'rel="canonical" href="https://lesscenarios.fr/actualite.html"', "CollectionPage"):
            self.assertIn(attendu, page)

    def test_liens_externes_securises(self):
        self.assertIn('target="_blank" rel="noopener noreferrer"', a.rendre_page(self.donnees()))

    def test_domaine_inconnu(self):
        self.assertEqual(a.domaine_du({"domaine": "inconnu"}), "autre")


class SitemapTest(unittest.TestCase):
    def test_met_a_jour_la_date(self):
        s = "<url>\n<loc>https://lesscenarios.fr/actualite.html</loc>\n<lastmod>2026-12-01</lastmod>\n</url>"
        self.assertIn("<lastmod>2026-12-06</lastmod>", a.maj_sitemap(s, "2026-12-06"))

    def test_entree_absente_rien_ne_change(self):
        s = "<url><loc>https://lesscenarios.fr/autre.html</loc><lastmod>2026-12-01</lastmod></url>"
        self.assertEqual(a.maj_sitemap(s, "2026-12-06"), s)


if __name__ == "__main__":
    unittest.main()
