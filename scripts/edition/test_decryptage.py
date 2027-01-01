import unittest
import json
import unittest.mock

import decryptage as d

SOURCES = [{"url": "https://www.lemonde.fr/a", "texte": "L'État empruntera 340 milliards d'euros en 2027, un record."},
           {"url": "https://www.latribune.fr/b", "texte": "La France veut lever 340 milliards d’euros en 2027 sur les marchés."},
           {"url": "https://www.francetvinfo.fr/c", "texte": "Le montant prévu atteint 310 milliards d'euros l'an prochain."}]


SUITE = {"intertitre": "La suite", "paragraphes": [{"texte": "La France emprunte.", "faits": [1]}]}


def fait(texte, *preuves):
    return {"fait": texte, "preuves": [{"source": i, "citation": c} for i, c in preuves]}


class ControleTest(unittest.TestCase):
    bon = fait("La France empruntera 340 milliards d'euros en 2027.", (0, "empruntera 340 milliards d'euros en 2027"),
               (1, "lever 340 milliards d'euros en 2027"))

    def test_deux_medias_et_phrase_exacte(self):
        self.assertEqual(len(d.faits_confirmes([self.bon], SOURCES)), 1)
        invente = fait("Le taux atteindra 9 %.", (0, "le taux atteindra 9 % l'an prochain"), (1, "un taux de 9 % est attendu"))
        seul = fait("C'est un record.", (0, "340 milliards d'euros en 2027, un record"))
        self.assertEqual(d.faits_confirmes([invente, seul], SOURCES), [])

    def test_points_de_milliers_des_depeches(self):
        self.assertEqual(d.nombres("450.000 postes, 2.200 euros"), {"450000", "2200"})
        self.assertEqual(d.nombres("0.125 et 12.5 %"), {"0.125", "12.5%"})

    def test_un_nombre_qui_differe_entre_les_sources_est_ecarte(self):
        faux = fait("La France empruntera 310 milliards.", (0, "empruntera 340 milliards d'euros"),
                    (2, "atteint 310 milliards d'euros"))
        self.assertEqual(d.faits_confirmes([faux], SOURCES), [])

    def test_nombres_noms_et_citations_inventes_sont_refuses(self):
        faits = d.faits_confirmes([self.bon], SOURCES)
        article = {"titre": "Un emprunt record", "chapeau": "La France empruntera 340 milliards d'euros en 2027.",
                   "sections": [{"intertitre": "Les faits", "paragraphes": [
                       {"texte": "Selon Christine Lagarde, la France paiera 80 milliards. « Une dette hors de contrôle »", "faits": [1]},
                       {"texte": "Un paragraphe sans appui.", "faits": []}]}, SUITE], "lexique": []}
        soucis = " | ".join(d.problemes_du_texte(article, faits, SOURCES))
        for attendu in ("80", "Lagarde", "hors de contrôle", "aucun fait cité"):
            self.assertIn(attendu, soucis)

    def test_une_attribution_ajoutee_est_refusee(self):
        faits = d.faits_confirmes([self.bon], SOURCES)
        article = {"titre": "T", "chapeau": "C", "sections": [SUITE, {"intertitre": "I", "paragraphes": [
            {"texte": "Selon Bercy, la France empruntera 340 milliards d'euros.", "faits": [1]}]}]}
        self.assertIn("attribution", " ".join(d.problemes_du_texte(article, faits, SOURCES)))

    def test_nombres_comparables(self):
        self.assertEqual(d.nombres("1 500 et 1,5"), {"1500", "1.5"})
        self.assertEqual(d.nombres("1,500 and 1.5"), {"1500", "1.5"})

    def test_une_objection_ne_fait_reecrire_que_sa_phrase(self):
        """1er janvier 2027 : deux articles payés puis refusés, parce que chaque objection faisait réécrire tout le texte."""
        long = " ".join(["Le budget est publié au Journal officiel."] * 60)
        article = {"titre": "Le budget est publié", "chapeau": "Le budget est publié.", "lexique": [], "sections": [
            {"intertitre": "Le budget est publié", "paragraphes": [{"texte": long + " La dette explosera demain.", "faits": [1]}]},
            {"intertitre": "Le Journal officiel le publie", "paragraphes": [{"texte": long, "faits": [1]}]}]}
        faits = [{"id": 1, "fait": "Le budget est publié au Journal officiel.", "preuves": [{"source": 0, "citation": "le budget est publié"}]}]
        avis = lambda a, *_: ["La dette explosera demain. : non prouvé"] if "explosera" in json.dumps(a) else []
        for reponse in ("Le budget est publié.", ""):                # corrigée, ou retirée quand rien ne la prouve
            with unittest.mock.patch.object(d, "rediger", return_value=article) as ecrit, unittest.mock.patch.object(d, "relire", side_effect=avis), \
                    unittest.mock.patch.object(d, "cartes", return_value=[]), \
                    unittest.mock.patch.object(d, "demander", return_value={"phrases": [{"n": 0, "texte": reponse, "faits": [1]}]}):
                fiche = d.ecrire_article({}, {"titre": "X"}, faits, [{"texte": "le budget est publié"}], "cle", [])
            self.assertEqual((fiche["statut"], ecrit.call_count), ("brouillon", 1))
            self.assertNotIn("explosera", json.dumps(fiche["article"]))

    def test_un_fait_deja_recoupe_ne_demande_pas_de_media(self):
        faits = [{"id": 1, "fait": "Le budget est publié au Journal officiel."}, {"id": 2, "media": "LCP", "fait": "Selon LCP : Le budget est publié."},
                 {"id": 3, "media": "LCP", "fait": "Selon LCP : Des députés critiquent la taxe."}]
        self.assertEqual([(f["id"], f["fait"][-5:]) for f in d.sans_redites(faits)], [(1, "ciel."), (2, "taxe.")])

    def test_les_phrases_contestees_sont_retirees(self):
        article = {"titre": "T", "chapeau": "C",
                   "sections": [{"intertitre": "I", "paragraphes": [{"texte": "La France emprunte. La dette explosera demain.", "faits": [1]}]}, SUITE],
                   "lexique": [{"terme": "Dette", "definition": "Une somme due."}]}
        propre = d.elaguer(article, ["La dette explosera demain. : non prouvé"])
        self.assertEqual(propre["sections"][0]["paragraphes"][0]["texte"], "La France emprunte.")
        self.assertEqual(len(propre["lexique"]), 1)

    def test_les_liens_du_meme_evenement_s_ajoutent(self):
        sujet = {"id": "a", "liens": ["https://lcp.fr/1", "https://rtbf.be/2"]}
        autres = [sujet, {"id": "b", "liens": ["https://rtbf.be/2", "https://france24.com/3"]}, {"id": "c", "liens": ["https://x.fr/9"]}]
        self.assertEqual(d.liens_du_sujet(sujet, autres), ["https://lcp.fr/1", "https://rtbf.be/2", "https://france24.com/3"])

    def test_la_presentation_ecarte_deces_sport_et_sujets_a_un_media(self):
        base = {"date": "2026-12-24", "importance_note": 5, "domaine_slug": "economie-entreprises", "source": "A, B, C",
                "liens": ["https://a.fr/1", "https://b.fr/1"]}
        items = [dict(base, id="ok", titre="La France emprunte"), dict(base, id="d", titre="Mort de X"),
                 dict(base, id="s", titre="Match", domaine_slug="sport"), dict(base, id="1", titre="Seul", source="A")]
        self.assertEqual([x["id"] for x in d.candidats(items, set())], ["ok"])


class ArticleComplet(unittest.TestCase):
    """24 décembre 2026 : un article trop superficiel (listes non lues, article le plus riche ignoré, mesures d'un seul média perdues)."""
    SRC = [{"url": "https://lcp.fr/a", "texte": "La construction de 20.000 places de prison est prévue par le candidat."},
           {"url": "https://inconnu.example/b", "texte": "La suppression de 30.000 lits est prévue par le candidat."}]
    FAITS = [{"fait": "Il veut construire 20 000 places de prison.", "preuves": [{"source": 0, "citation": "La construction de 20.000 places de prison est prévue par le candidat."}]},
             {"fait": "Il veut supprimer 30 000 lits.", "preuves": [{"source": 1, "citation": "La suppression de 30.000 lits est prévue par le candidat."}]}]

    def test_un_seul_media_suivi_accepte_mais_marque(self):
        self.assertEqual(d.faits_confirmes(self.FAITS, self.SRC), [])
        g = d.faits_confirmes(self.FAITS, self.SRC, seul=True)
        self.assertEqual([(f["fait"], f["media"]) for f in g], [("Il veut construire 20 000 places de prison.", "LCP")])

    def test_le_media_doit_etre_nomme(self):
        f = [dict(x, fait="Selon LCP : " + x["fait"]) for x in d.faits_confirmes(self.FAITS, self.SRC, seul=True)]
        def article(t):
            sec = [{"intertitre": "Les places de prison", "paragraphes": [{"texte": x, "faits": [1]}]} for x in (t, "Selon LCP, il veut construire des places de prison.")]
            return {"titre": "Places de prison", "chapeau": "Il veut construire des places.", "sections": sec, "lexique": []}
        self.assertTrue(any("média à nommer" in x for x in d.problemes_du_texte(article("Il veut construire 20 000 places de prison."), f, self.SRC)))
        self.assertFalse(d.problemes_du_texte(article("Selon LCP, il veut construire 20 000 places de prison."), f, self.SRC))

    def test_sources_discordantes_refusees_avant_le_modele_cher(self):
        sources = self.SRC + [{"url": "https://www.lemonde.fr/c", "texte": "Autre chose."}]
        avant = d.extraire, d.confirmer, d.assez_de_medias
        d.extraire, d.assez_de_medias = (lambda *_: self.FAITS), (lambda _: True)
        d.confirmer = lambda *_: self.fail("appel payant alors que les sources ne concordent pas")
        try:
            fiche = d.produire({"id": "x", "titre": "X"}, "cle", sources)
        finally:
            d.extraire, d.confirmer, d.assez_de_medias = avant
        self.assertEqual(fiche["statut"], "refusé")
        self.assertIn("sources trop peu concordantes", fiche["motif"])

    def test_les_articles_les_plus_complets_sont_lus(self):
        liens = [f"https://m{n}.fr/a" for n in range(12)]
        lus = d.lire_sources(liens, lire=lambda u, max_chars: "x" * (100 + 10 * liens.index(u)))
        self.assertEqual(len(lus), d.SOURCES_MAX)
        self.assertEqual(lus[0]["url"], liens[-1])

    def test_cartes_des_reseaux_recopiees_mot_pour_mot(self):
        """Le carrousel explicatif ne contient que des phrases de l'article, dans l'ordre de l'article (28 décembre 2026)."""
        import decryptage as d
        une, deux = "Le port a été visé par des avions partis de la côte voisine, au milieu de la nuit.", "Le commerce entre les deux pays reste interdit depuis plus de soixante ans."
        art = {"sections": [{"intertitre": "Une nuit", "paragraphes": [{"texte": une, "faits": [1]}]},
                            {"intertitre": "Un blocage", "paragraphes": [{"texte": deux, "faits": [2]}]}]}
        self.assertEqual([c["titre"] for c in d.cartes_valables([{"titre": "Un blocage", "texte": deux}, {"titre": "Une nuit", "texte": une}], art)], ["Une nuit", "Un blocage"])
        self.assertEqual(d.cartes_valables([{"titre": "Une nuit", "texte": deux}, {"titre": "Inventé", "texte": une},
                                            {"titre": "Un blocage", "texte": deux.replace("soixante", "cent")}, None], art), [])
        cite = "Donald Trump a signé la loi sur les véhicules connectés, selon Le Figaro."            # jamais un média sur une carte (31 décembre 2026)
        art2 = {"sections": [{"intertitre": "Un blocage", "paragraphes": [{"texte": f"{cite} {deux}", "faits": [1]}]}, art["sections"][0]]}
        self.assertEqual(d.cartes_valables([{"titre": "Un blocage", "texte": cite}], art2), [])
        self.assertEqual(d.cartes_de_secours(art2)[0]["texte"], deux)
        with unittest.mock.patch.object(d, "demander", side_effect=OSError):          # modèle en panne : les cartes existent quand même
            self.assertEqual(d.cartes(art, "k", []), [{"titre": "Une nuit", "texte": une}, {"titre": "Un blocage", "texte": deux}])


if __name__ == "__main__":
    unittest.main()
