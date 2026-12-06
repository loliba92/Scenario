import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402


def cand(id_, titre, medias=("Le Monde", "France Info"), score=70, domaine="france", decision="écarté",
         motif="porte 2 : x", liens=None, dossier=None, rang=1):
    return {"id": id_, "rang": rang, "titre_brut": titre, "medias": list(medias), "domaine": domaine,
            "decision": decision, "motif": motif, "score": {"total": score},
            "articles": liens if liens is not None else [{"source": "Le Monde — international", "titre": titre, "lien": f"https://exemple.fr/{id_}"}],
            "dossier": dossier or {}, "date_la_plus_recente": "2026-12-06T03:30:04+00:00"}


def veille(jour="2026-12-06", candidats=(), prochains=()):
    return {"genere_le": jour, "sources": {"articles_lus": 1234}, "candidats": list(candidats), "prochains_sujets": list(prochains)}


class TitresTest(unittest.TestCase):
    def test_prefere_le_titre_francais(self):
        c = cand("x", "Gaia unveils the new map of the galaxy", liens=[
            {"source": "BBC", "titre": "Gaia unveils the new map of the galaxy", "lien": "https://a.fr/1"},
            {"source": "Le Monde", "titre": "La carte de la Voie lactée dévoilée par Gaia pour les astronomes", "lien": "https://a.fr/2"}])
        titre, fr = a.choisir_titre(c)
        self.assertTrue(fr)
        self.assertTrue(titre.startswith("La carte"))

    def test_titre_anglais_seul_non_francais(self):
        self.assertFalse(a.choisir_titre(cand("x", "Highway tunnel fire in China kills 26"))[1])


class EligibiliteTest(unittest.TestCase):
    def test_un_seul_media_refuse(self):
        self.assertFalse(a.eligible(cand("x", "t", medias=("Le Monde",))))
        self.assertFalse(a.eligible(cand("x", "t", motif="porte 1 : 1 média seulement")))

    def test_sans_lien_sur_refuse(self):
        self.assertFalse(a.eligible(cand("x", "t", liens=[{"source": "s", "titre": "t", "lien": "javascript:alert(1)"}])))

    def test_deux_medias_acceptes(self):
        self.assertTrue(a.eligible(cand("x", "t")))


class HistoriqueTest(unittest.TestCase):
    def test_anglais_ecarte_et_francais_garde(self):
        v = veille(candidats=[cand("fr", "Le budget est adopté par les députés en France"), cand("en", "Highway tunnel fire in China kills 26", rang=2)])
        d = a.fusionner({}, v)
        self.assertEqual([i["id"] for i in d["jours"]["2026-12-06"]], ["fr"])

    def test_idempotent_le_meme_jour(self):
        v = veille(candidats=[cand("fr", "Le budget est adopté par les députés en France")])
        d1 = a.fusionner({}, v)
        d2 = a.fusionner(d1, v)
        self.assertEqual(d1["jours"], d2["jours"])

    def test_un_sujet_deja_vu_un_jour_precedent_n_est_pas_repete(self):
        v1 = veille("2026-12-05", [cand("fr", "Le budget est adopté par les députés en France")])
        v2 = veille("2026-12-06", [cand("fr", "Le budget est adopté par les députés en France"),
                                   cand("neuf", "Les prix de l'énergie baissent dans les pays de la zone euro", rang=2)])
        d = a.fusionner(a.fusionner({}, v1), v2)
        self.assertEqual([i["id"] for i in d["jours"]["2026-12-06"]], ["neuf"])
        self.assertEqual([i["id"] for i in d["jours"]["2026-12-05"]], ["fr"])

    def test_garde_sept_jours(self):
        d = {}
        for n in range(1, 10):
            d = a.fusionner(d, veille(f"2026-12-{n:02d}", [cand(f"s{n}", f"Le sujet numéro {n} est repris par les médias de la presse")]))
        self.assertEqual(len(d["jours"]), a.JOURS_CONSERVES)
        self.assertNotIn("2026-12-01", d["jours"])

    def test_sujet_retenu_prevu_a_son_jour(self):
        dossier = {"accroche": "La présidentielle 2027 peut-elle changer de date ?", "question": "Le Conseil peut-il modifier les dates ?"}
        v = veille(candidats=[cand("sc", "Retailleau saisit le Conseil constitutionnel pour les dates de la présidentielle",
                                   decision="ajouté", motif="", dossier=dossier)],
                   prochains=[{"date": "2026-12-09", "jour": "mercredi", "section": "actualite_francaise",
                               "titre": "La présidentielle 2027 peut-elle changer de date ?"}])
        item = a.fusionner({}, v, archives=[])["jours"]["2026-12-06"][0]
        self.assertEqual(item["couverture"]["etat"], "prevu")
        self.assertEqual(item["couverture"]["date"], "2026-12-09")


class CouvertureTest(unittest.TestCase):
    ARCHIVES = [{"date": "2026-12-02", "domaine": "Politique", "titre": "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir derrière un candidat ?", "question": ""}]
    PROCHAINS = [{"date": "2026-12-09", "titre": "La présidentielle 2027 peut-elle changer de date à cause du 1er-Mai ?"}]

    def test_doublon_d_une_edition_publiee_donne_traite_avec_la_date(self):
        c = cand("x", "t", motif="porte 4 : doublon de « Présidentielle 2027 : la droite et le centre peuvent-ils s'unir derrière un candidat ? »")
        r = a.couverture(c, self.PROCHAINS, self.ARCHIVES)
        self.assertEqual((r["etat"], r["date"]), ("traite", "2026-12-02"))

    def test_doublon_d_un_sujet_programme_donne_prevu(self):
        c = cand("x", "t", motif="porte 4 : doublon de « La présidentielle 2027 peut-elle changer de date à cause du 1er-Mai ? »")
        r = a.couverture(c, self.PROCHAINS, self.ARCHIVES)
        self.assertEqual((r["etat"], r["date"]), ("prevu", "2026-12-09"))

    def test_doublon_d_un_sujet_en_file_sans_jour(self):
        c = cand("x", "t", motif="porte 4 : doublon de « Ligue 1 : le foot français peut-il survivre à l'effondrement de ses droits TV ? »")
        self.assertEqual(a.couverture(c, self.PROCHAINS, self.ARCHIVES)["etat"], "file")

    def test_autres_ecarts_donnent_pas_d_edition(self):
        for motif, raison in (("porte 2 : fait divers", "fait"), ("porte 5 : thème « x » déjà présent", "theme"), ("porte 6 : section pleine", "stock")):
            r = a.couverture(cand("x", "t", motif=motif), self.PROCHAINS, self.ARCHIVES)
            self.assertEqual((r["etat"], r["raison"]), ("non", raison))

    def test_un_sujet_prevu_dont_le_jour_est_passe_devient_traite(self):
        import datetime as dt
        item = {"couverture": {"etat": "prevu", "date": "2026-12-09", "titre": "x"}}
        self.assertEqual(a.verdict(item, dt.date(2026, 12, 8))["etat"], "prevu")
        self.assertEqual(a.verdict(item, dt.date(2026, 12, 10))["etat"], "traite")

    def test_verdict_visible_sur_la_carte(self):
        import datetime as dt
        item = a.construire_item(cand("x", "Le budget est adopté par les députés en France", motif="porte 2 : fait divers"), [], [])
        html = a.carte(item, dt.date(2026, 12, 6))
        self.assertIn("Pas d'édition prévue", html)
        self.assertIn('data-etat="non"', html)


class RenduTest(unittest.TestCase):
    def donnees(self):
        v = veille(candidats=[cand("fr", 'Le <script>alert(1)</script> budget "adopté" : et après ?')],
                   prochains=[{"date": "2026-12-07", "jour": "lundi", "section": "geopolitique", "titre": "L'Espagne bascule à droite ?"}])
        return a.fusionner({}, v)

    def test_html_echappe(self):
        page = a.rendre_page(self.donnees())
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("{{", page)

    def test_blocs_presents(self):
        page = a.rendre_page(self.donnees())
        for attendu in ("Prochainement dans Scénario", "À la une", "Pas d'édition", 'rel="canonical" href="https://lesscenarios.fr/actualite.html"',
                        "Aujourd&#x27;hui", "CollectionPage"):
            self.assertIn(attendu, page)

    def test_liens_externes_securises(self):
        page = a.rendre_page(self.donnees())
        self.assertIn('target="_blank" rel="noopener noreferrer"', page)

    def test_une_ancre_vers_le_nom_de_domaine_connu_seulement(self):
        self.assertEqual(a.domaine_du({"domaine": "inconnu"}), "autre")
        self.assertEqual(a.domaine_du({"domaine": None}), "autre")


class SitemapTest(unittest.TestCase):
    def test_met_a_jour_la_date(self):
        s = "<url>\n<loc>https://lesscenarios.fr/actualite.html</loc>\n<lastmod>2026-12-01</lastmod>\n</url>"
        self.assertIn("<lastmod>2026-12-06</lastmod>", a.maj_sitemap(s, "2026-12-06"))

    def test_entree_absente_rien_ne_change(self):
        s = "<url><loc>https://lesscenarios.fr/autre.html</loc><lastmod>2026-12-01</lastmod></url>"
        self.assertEqual(a.maj_sitemap(s, "2026-12-06"), s)


if __name__ == "__main__":
    unittest.main()
