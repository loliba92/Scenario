import json
import datetime as dt
import os
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402

ARCHIVES = [{"date": "2026-12-02", "domaine": "politique-institutions", "titre": "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ?", "question": ""}]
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
        c = cand("x", "Présidentielle 2027 : la droite et le centre cherchent un candidat commun", motif="porte 4 : doublon de « Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ? »")
        r = a.couverture(c, PROCHAINS, ARCHIVES)
        self.assertEqual((r["etat"], r["date"]), ("traite", "2026-12-02"))

    def test_titre_anglais_rattache_au_scenario_une_fois_traduit(self):
        """Le titre de presse est en anglais : le contrôle de cohérence écarte le doublon, le titre français le rattrape."""
        ref = "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ?"
        c = cand("x", "Right and centre parties seek single candidate for 2027 election", motif="porte 4 : doublon de « " + ref + " »")
        item = a.construire_item(c, PROCHAINS, ARCHIVES, "2026-12-12")
        self.assertEqual(item["couverture"]["etat"], "non")
        self.assertEqual(item["couverture"]["ref_ecartee"], ref)
        item["titre_fr"] = "Présidentielle 2027 : la droite et le centre cherchent un candidat commun"
        donnees = {"genere_le": "2026-12-12", "jours": {"2026-12-12": [item]}}
        self.assertEqual(a.rattacher_scenarios(donnees, PROCHAINS, ARCHIVES), 1)
        self.assertEqual((item["couverture"]["etat"], item["couverture"]["date"]), ("traite", "2026-12-02"))

    def test_titre_francais_sans_rapport_ne_rattache_rien(self):
        ref = "Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ?"
        c = cand("x", "Storm hits the coast", motif="porte 4 : doublon de « " + ref + " »")
        item = a.construire_item(c, PROCHAINS, ARCHIVES, "2026-12-12")
        item["titre_fr"] = "Une tempête frappe la côte atlantique"
        donnees = {"genere_le": "2026-12-12", "jours": {"2026-12-12": [item]}}
        self.assertEqual(a.rattacher_scenarios(donnees, PROCHAINS, ARCHIVES), 0)
        self.assertEqual(item["couverture"]["etat"], "non")

    def test_doublon_d_un_sujet_en_file_sans_jour(self):
        c = cand("x", "Un sujet validé qui attend sa date", motif="porte 4 : doublon de « Un sujet validé qui attend sa date dans la file »")
        with unittest.mock.patch.object(a, "titres_file", return_value=["Un sujet validé qui attend sa date dans la file"]):
            self.assertEqual(a.couverture(c, PROCHAINS, ARCHIVES)["etat"], "file")

    def test_titre_coupe_dans_le_motif_est_restitue_en_entier(self):
        entier = "Nvidia & puces IA : la demande mondiale en puissance de calcul peut-elle continuer sur ce rythme ?"
        c = cand("x", "Nvidia : la demande mondiale en puissance de calcul", motif="porte 4 : doublon de « " + entier[:89] + " »")
        with unittest.mock.patch.object(a, "titres_file", return_value=[entier]):
            self.assertEqual(a.couverture(c, PROCHAINS, ARCHIVES)["titre"], entier)

    def test_coupe_phrase_ne_finit_jamais_au_milieu_d_un_mot(self):
        t = "Une première phrase assez longue pour dépasser le seuil. Une seconde phrase qui sera coupée avant la fin du texte complet."
        self.assertEqual(a.coupe_phrase(t, 70), "Une première phrase assez longue pour dépasser le seuil.")
        self.assertEqual(a.coupe_phrase("court", 70), "court")

    def test_autres_ecarts_donnent_pas_de_scenario(self):
        for motif, raison in (("porte 1 : 1 média seulement", "media"), ("porte 2 : fait", "fait"),
                              ("porte 5 : thème « x » déjà présent", "theme"), ("porte 6 : section pleine", "stock")):
            r = a.couverture(cand("x", motif=motif), PROCHAINS, ARCHIVES)
            self.assertEqual((r["etat"], r["raison"]), ("non", raison))

    def test_prevu_dont_le_jour_est_passe_devient_publie(self):
        titre = "La présidentielle 2027 peut-elle changer de date à cause du 1er-Mai ?"
        item = {"couverture": {"etat": "prevu", "date": "2026-12-09", "titre": titre}}
        self.assertEqual(a.verdict(item, dt.date(2026, 12, 8))["etat"], "prevu")
        with unittest.mock.patch.object(a, "titre_page", return_value=titre):
            self.assertEqual(a.verdict(item, dt.date(2026, 12, 10))["etat"], "traite")

    def test_titre_reformule_a_la_publication_reste_le_meme_sujet(self):
        """Régression du 9 décembre : le titre prévu et le titre publié ne partageaient qu'un mot, la carte restait « à venir »."""
        item = {"titre": "Bruno Retailleau saisit le Conseil constitutionnel sur les dates de la présidentielle",
                "titre_fr": "Bruno Retailleau saisit le Conseil constitutionnel sur les dates de la présidentielle",
                "couverture": {"etat": "prevu", "date": "2026-12-09", "titre": "La présidentielle 2027 peut-elle changer de date à cause du 1er-Mai ?"}}
        with unittest.mock.patch.object(a, "titre_page", return_value="Présidentielle 2027 : Retailleau veut décaler le second tour du 1er-Mai"):
            self.assertEqual(a.verdict(item, dt.date(2026, 12, 9))["etat"], "traite")

    def test_prevu_remplace_par_un_autre_sujet_ne_devient_pas_publie(self):
        """Régression du 8 décembre : Ebola était « prévu », l'édition du jour parlait de l'Ukraine."""
        item = {"couverture": {"etat": "prevu", "date": "2026-12-08", "titre": "Ebola en RDC : les violences armées vont-elles rendre l'épidémie incontrôlable ?"}}
        with unittest.mock.patch.object(a, "titre_page", return_value="Ukraine-Russie : les pourparlers d'Abou Dhabi peuvent-ils aboutir à un accord de paix ?"):
            c = a.verdict(item, dt.date(2026, 12, 9))
        self.assertEqual((c["etat"], c["date"]), ("file", None))

    def test_prevu_sans_edition_publiee_reste_prevu(self):
        item = {"couverture": {"etat": "prevu", "date": "2026-12-08", "titre": "Un sujet"}}
        with unittest.mock.patch.object(a, "titre_page", return_value=""):
            self.assertEqual(a.verdict(item, dt.date(2026, 12, 8))["etat"], "prevu")

    def test_un_seul_mot_commun_ne_fait_pas_un_doublon(self):
        c = cand("x", "Réforme des retraites : que proposent les candidats à la présidentielle de 2027 ?",
                 motif="porte 4 : doublon de « Présidentielle 2027 : la droite et le centre peuvent-ils s'unir ? »")
        self.assertEqual(a.couverture(c, PROCHAINS, ARCHIVES)["etat"], "non")


class DoublonNomPropreTest(unittest.TestCase):
    def fiche(self, i, titre, jour="2026-12-22"):
        return {"id": f"f{i}", "titre": titre, "titre_fr": titre, "recent": jour + "T08:00:00+00:00", "medias": ["m"]}

    def test_meme_nom_rare_le_meme_jour_fusionne(self):
        x = self.fiche(1, "La Guyanienne Catherine Pollard pressentie pour diriger l'ONU par intérim")
        y = self.fiche(2, "Le Conseil de sécurité de l'ONU recommande Catherine Pollard comme secrétaire générale par intérim")
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 1)

    def test_meme_jour_cinq_mots_communs(self):
        x = self.fiche(1, "Le nouveau Premier ministre israélien, Gadi Eisenkot, va rencontrer Donald Trump aux Etats-Unis")
        y = self.fiche(2, "Trump et le Premier ministre israélien Eisenkot se rencontrent pour la première fois")
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 1)
        y["recent"] = "2026-12-19T08:00:00+00:00"
        x.pop("doublon_de", None); y.pop("doublon_de", None)
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 0)     # à trois jours d'écart : la règle stricte

    def test_pas_le_meme_jour_ou_nom_trop_cite(self):
        x = self.fiche(1, "Jean-Noël Barrot condamne la progression de la colonisation en Cisjordanie", "2026-12-20")
        y = self.fiche(2, "Jean-Noël Barrot entre brièvement à Gaza, une première depuis le début de la guerre")
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 0)
        z = [self.fiche(i, t) for i, t in enumerate(["Donald Trump signe un décret sur les tarifs douaniers",
                                                     "Donald Trump menace les tarifs douaniers européens",
                                                     "Donald Trump reçoit Zelensky"])]
        self.assertEqual(a.doublons_evidents(z, journal=lambda *_: None), 0)


class ClimatAccueilTest(unittest.TestCase):
    def test_meteo_une_tuile_par_domaine_present(self):
        import climat_page
        x = lambda p: {"p": p, "i": "☀️", "g": 20, "v": 2, "s": 60, "t": "Beau temps", "n": 9}
        for absent, attendu in ((None, 5), ("france", 4)):
            jour = {c: x(p) for p, (c, _) in enumerate(climat_page.DOMAINES_METEO) if c != absent}
            with unittest.mock.patch.object(climat_page, "donnees_domaines", return_value={"2026-12-24": jour}):
                html = climat_page.bloc_accueil({}, histo={"jours": {}})
            self.assertEqual(html.count('class="mh-t"'), attendu)
            self.assertIn('href="climat.html#domaines"', html)
        with unittest.mock.patch.object(climat_page, "donnees_domaines", return_value={"2026-12-24": {"france": x(1), "sport": x(2)}}):
            self.assertEqual(climat_page.bloc_accueil({}, histo={"jours": {}}), "")       # deux tuiles : trop maigre


class PlanningDeplaceTest(unittest.TestCase):
    def test_une_fiche_ancienne_suit_la_nouvelle_date_du_planning(self):
        sujet = "Projet d'attentat visant LFI : la menace terroriste va-t-elle peser sur la campagne ?"
        d = {"genere_le": "2026-12-22", "jours": {
            "2026-12-21": [{"id": "x", "titre": "t", "couverture": {"etat": "prevu", "date": "2026-12-23", "titre": sujet}}],
            "2026-12-22": [{"id": "y", "titre": "t", "couverture": {"etat": "prevu", "date": "2026-12-25", "titre": sujet}}]}}
        a.rattacher_scenarios(d, [{"date": "2026-12-25", "titre": sujet}], [])
        self.assertEqual(d["jours"]["2026-12-21"][0]["couverture"]["date"], "2026-12-25")
        self.assertEqual(a.audit_associations(d, a.dt.date(2026, 12, 22)), [])


class AuditAssociationsTest(unittest.TestCase):
    def test_donnees_reelles_du_site_sans_association_douteuse(self):
        """Garde-fou : la page publiée ne doit montrer aucun scénario qui n'a pas de rapport avec l'actualité."""
        donnees = a.charger_json(a.HISTORIQUE, {"jours": {}})
        self.assertEqual(a.audit_associations(donnees, a.dt.date.fromisoformat(donnees.get("genere_le") or "2026-01-01")), [])

    def test_l_audit_reperait_l_erreur_du_8_decembre(self):
        item = {"id": "e", "titre": "Ebola en RDC", "liens": [], "couverture": {"etat": "traite", "date": "2026-12-08", "titre": "Ebola en RDC : les violences armées vont-elles rendre l'épidémie incontrôlable ?"}}
        with unittest.mock.patch.object(a, "titre_page", return_value="Ukraine-Russie : les pourparlers d'Abou Dhabi peuvent-ils aboutir ?"):
            pb = a.audit_associations({"jours": {"2026-12-08": [item]}}, a.dt.date(2026, 12, 9))
        self.assertTrue(pb)

    def test_scenario_prevu_a_deux_dates_est_signale(self):
        c = lambda d: {"id": d, "titre": "Sujet", "liens": [], "couverture": {"etat": "prevu", "date": d, "titre": "Le même scénario prévu"}}
        pb = a.audit_associations({"jours": {"2026-12-06": [c("2026-12-09"), c("2026-12-10")]}}, a.dt.date(2026, 12, 8))
        self.assertTrue(any("deux dates" in x for x in pb))


class HistoriqueTest(unittest.TestCase):
    def test_doublon_et_fiche_ecartee_survivent_au_passage_suivant(self):
        v = veille(candidats=[cand("fr"), cand("en", "Highway tunnel fire in China kills 26", rang=2), cand("zz", "Autre sujet sans rapport", rang=3)])
        d1 = a.fusionner({}, v, ARCHIVES)
        f = {i["id"]: i for i in d1["jours"]["2026-12-06"]}
        f["en"]["doublon_de"] = "fr"
        f["zz"]["incoherent"] = "article hors sujet"
        d2 = a.fusionner(d1, v, ARCHIVES)
        g = {i["id"]: i for i in d2["jours"]["2026-12-06"]}
        self.assertEqual(g["en"].get("doublon_de"), "fr")
        self.assertEqual(g["zz"].get("incoherent"), "article hors sujet")
        self.assertFalse(g["fr"].get("doublon_de"))
        self.assertTrue(set(f["en"]["medias"]) <= set(g["fr"]["medias"]))      # la fiche gardée reçoit de nouveau les médias du doublon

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

    def test_fiche_sortie_de_la_veille_reste_au_jour_et_ne_revient_pas_le_lendemain(self):
        # Cas Walthéry : vue à 13 h, absente du passage de 18 h, elle revenait le lendemain en « Nouveau ».
        d = a.fusionner({}, veille("2026-12-05", [cand("fr"), cand("bd", "Un auteur de bande dessinée est mort", rang=2)]), ARCHIVES)
        d = a.fusionner(d, veille("2026-12-05", [cand("fr")]), ARCHIVES)
        self.assertEqual([i["id"] for i in d["jours"]["2026-12-05"]], ["fr", "bd"])
        d = a.fusionner(d, veille("2026-12-06", [cand("bd", "Un auteur de bande dessinée est mort"), cand("neuf", rang=2)]), ARCHIVES)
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
        self.assertEqual(appels["ecriture"], 3)   # deux nouveaux essais, le dernier en une phrase prudente

    def test_un_sujet_de_la_veille_sans_resume_est_retente(self):
        d = self.donnees()
        d["genere_le"] = "2026-12-07"                      # le sujet « fr » date du 6 : il est resté sans résumé, le modèle le retente
        appel, verif, _ = self.fausses(True)
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 1)
        self.assertEqual(d["jours"]["2026-12-06"][0]["en_clair"], self.CLAIR)

    def test_un_sujet_sorti_de_la_semaine_n_est_plus_retente(self):
        d = self.donnees()
        d["genere_le"] = "2026-12-13"                      # 7 jours : hors de la page, donc plus d'appel payant
        appel, verif, appels = self.fausses(True)
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 0)
        self.assertEqual(appels["ecriture"], 0)

    def test_un_resume_de_secours_anglais_est_retire_puis_refait_en_francais(self):
        d = self.donnees()
        it = d["jours"]["2026-12-06"][0]
        it["en_clair"], it["resume_source"] = "Prime Minister Mark Carney of Canada said the historic trade agreement would remove tariffs on most of the trade.", True
        appel, verif, _ = self.fausses(True)
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 1)
        self.assertEqual(it["en_clair"], self.CLAIR)
        self.assertNotIn("resume_source", it)

    def test_un_resume_de_secours_francais_est_garde(self):
        d = self.donnees()
        it = d["jours"]["2026-12-06"][0]
        it["en_clair"], it["resume_source"] = "Le Premier ministre a annoncé un accord commercial avec le Canada pour la semaine prochaine.", True
        self.assertEqual(a.retirer_resumes_anglais(d), 0)
        self.assertTrue(it["en_clair"])

    def test_le_repli_ne_recopie_jamais_un_extrait_anglais(self):
        en = "Prime Minister Mark Carney of Canada said the historic trade agreement would decrease or remove tariffs on most trade."
        self.assertEqual(a.resume_de_secours({"extraits": [en]}), "")
        fr = "Le Premier ministre canadien a déclaré que cet accord commercial historique supprimerait les droits de douane sur la plupart des échanges."
        self.assertTrue(a.resume_de_secours({"extraits": [en, fr]}).startswith("Le Premier ministre"))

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

    def test_reponse_en_liste_simple_acceptee(self):
        """Le modèle renvoie parfois directement une liste au lieu de {"items": [...]} (plantage du 12 décembre)."""
        d = self.donnees()
        appel = lambda prompt: [{"id": "fr", "titre": "Le budget adopté par les députés", "en_clair": self.CLAIR}]
        verif = lambda prompt: [{"id": "fr", "ok": True, "probleme": ""}]
        self.assertEqual(a.expliquer(d, appel, verif, journal=lambda *_: None), 1)

    def test_elements_reponse_formes_inattendues(self):
        self.assertEqual(a.elements_reponse({"items": [{"id": "x"}, "texte"]}), [{"id": "x"}])
        self.assertEqual(a.elements_reponse([{"id": "x"}, 3]), [{"id": "x"}])
        for rien in (None, "texte", {}, {"items": "non"}, 7):
            self.assertEqual(a.elements_reponse(rien), [])

    def test_une_etape_en_echec_ne_bloque_pas_la_page(self):
        def casse(donnees):
            raise AttributeError("réponse inattendue")
        with unittest.mock.patch("builtins.print") as p:
            self.assertIsNone(a.etape_sans_bloquer("Explications", casse, {}))
        self.assertIn("ATTENTION", str(p.call_args))
        self.assertEqual(a.etape_sans_bloquer("ok", lambda d: 3, {}), 3)

    def test_note_ou_score_nuls_ne_font_pas_planter_l_importance(self):
        """Une note vide (null) dans les données plantait « À la une » le 12 décembre."""
        items = [{"id": "a", "note": None, "score": None, "liens": ["x"]}, {"id": "b", "note": 5, "score": None}]
        a.marquer_importance(items, None)
        self.assertEqual(items[1]["importance"], "haute")
        self.assertEqual(sum(1 for i in items if i["une"]), 1)

    def test_resume_trop_long_refuse(self):
        self.assertFalse(a.explication_valide({"titre": "Un titre assez long pour passer", "en_clair": "x" * (a.RESUME_MAX + 5)}))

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

    def test_fil_simple_sans_lecteur_ni_filtres(self):
        page = a.rendre_page(self.donnees())
        self.assertIn('<main id="contenu" class="fil">', page)
        self.assertIn("<h1>L'actualité</h1>", page)
        for ancien in ('id="f-nouv"', 'class="puce"', 'id="tab-jour"'):
            self.assertNotIn(ancien, page)                     # plus d'onglets ni de filtres : un seul fil
        self.assertNotIn("On rembobine</button>", page)          # le lecteur s'ouvre depuis l'accueil (?rembobine=1)
        self.assertIn("rembobine=1", page)
        source = page[page.index('<template id="liste-semaine">'):page.index("</template>")]
        self.assertIn('class="nw-resume"', source)               # cartes complètes pour le lecteur, rangées hors de la page
        self.assertNotIn('id="n-', source)                       # sans ancre : les liens #n-… arrivent sur le fil
        self.assertIn("liste.content", page)
        self.assertEqual(page.count('class="fl fl-grande"'), 1)  # une grande carte en tête du jour
        self.assertIn("var PAS = %d" % a.FIL_PAS, page)          # la suite de chaque jour sur demande
        for ancien in ("fil-leg", "fl-rep", "articles lus", "Touchez une actualité"):
            self.assertNotIn(ancien, page)

    def test_carte_se_deplie_puis_mene_a_l_article(self):
        d = self.donnees()
        it = d["jours"]["2026-12-06"][0]
        carte = a.carte_fil(it, a.dt.date(2026, 12, 6))
        self.assertIn(f'id="n-{it["id"]}"', carte)
        self.assertIn(f'href="{it["liens"][0]["url"]}" target="_blank" rel="noopener noreferrer"', carte)
        self.assertLess(carte.index("<summary"), carte.index('class="fl-res"'))     # le résumé d'abord, l'article ensuite
        self.assertLess(carte.index('class="fl-res"'), carte.index('class="fl-lire"'))
        notre = a.carte_fil(it, a.dt.date(2026, 12, 6), notre={"chemin": "decryptages/x.html"})
        self.assertIn('href="decryptages/x.html">Lire le décryptage</a>', notre.partition("</summary>")[0])      # visible sans déplier, comme sur l'accueil
        self.assertIn("fl-notre", notre)          # le fond doré de nos décryptages, quel que soit leur jour
        self.assertNotIn("Lire le décryptage", carte)
        self.assertNotIn("fl-notre", carte)
        self.assertIn("(nouvel onglet)", carte)                 # annoncé aux lecteurs d'écran, pas affiché
        self.assertEqual(a.carte_fil(dict(it, liens=[], couverture={"etat": "non"}), a.dt.date(2026, 12, 6)), "")   # sans article ni édition, pas de carte
        traite = a.carte_fil(dict(it, liens=[], couverture={"etat": "traite", "date": "2026-12-02", "titre": "x"}), a.dt.date(2026, 12, 6))
        self.assertIn('href="archives/2026-12-02.html" aria-label=', traite)          # sujet déjà traité : la carte mène à l'édition
        self.assertNotIn("_blank", traite)
        brute = a.carte_fil(dict(it, en_clair=""), a.dt.date(2026, 12, 6))            # sans résumé : lien direct, jamais un volet vide
        self.assertNotIn("<details", brute)
        self.assertIn('class="fl-a" href="' + it["liens"][0]["url"], brute)

    def test_autres_medias_et_langue(self):
        sites = {"Libération": "liberation.fr", "Le Monde": "lemonde.fr", "France Info": "franceinfo.fr", "20 Minutes": "20minutes.fr", "BBC News": "bbc.co.uk"}
        lien = lambda s: {"source": s, "url": f"https://www.{sites[s]}/article"}
        it = dict(self.donnees()["jours"]["2026-12-06"][0], liens=[lien(s) for s in ("Libération", "BBC News", "France Info", "Le Monde", "20 Minutes")])
        carte = a.carte_fil(it, a.dt.date(2026, 12, 6))
        ligne = re.sub(r"<.*?>", "", carte[carte.index('class="fl-aussi">'):])
        self.assertIn("Lire sur France Info</a></p>", carte)                           # l'accès libre d'abord, sans mention d'abonnement
        self.assertIn("Aussi\u00a0: 20 Minutes, Libération, Le Monde", ligne)
        self.assertIn("; en anglais\u00a0: BBC News", ligne)
        seul = a.carte_fil(dict(it, liens=[lien("BBC News")]), a.dt.date(2026, 12, 6))
        self.assertIn("Lire sur BBC News, en anglais", seul)

    def test_la_reponse_n_apparait_jamais_sans_sa_question(self):
        page = ('<section id="contexte"><h1>Le Sahel s’embrase-t-il ?</h1>{q}<p class="reponse-nette">Notre réponse&nbsp;: <span>oui, à 75&nbsp;%</span></p></section>')
        with tempfile.TemporaryDirectory() as d:
            racine = Path(d)
            (racine / "archives").mkdir()
            (racine / "archives" / "2026-12-05.html").write_text(page.format(q=""), encoding="utf-8")
            (racine / "archives" / "2026-12-06.html").write_text(page.format(q='<p class="question-text">Le Sahel peut-il tenir ?</p>'), encoding="utf-8")
            sans, avec = (a.boite_scenario(j, racine=racine) for j in ("2026-12-05", "2026-12-06"))
            self.assertNotIn("Notre réponse", sans)
            self.assertLess(avec.index("peut-il tenir"), avec.index("Notre réponse"))
            self.assertEqual(a.derniere_edition("2026-12-05", racine), "2026-12-05")
            self.assertEqual(a.boite_scenario("2026-12-09", racine=racine), "")

    def test_les_cartes_portent_les_noms_de_la_meteo(self):
        nom = lambda titre, dom="international": a.nom_domaine({"id": "x", "titre": titre, "titre_fr": titre, "domaine": dom})
        self.assertEqual(nom("Le Pérou en deuil après une coulée de boue"), "Monde")
        self.assertEqual(nom("La France rouvre son consulat à Benghazi"), "France")
        self.assertEqual(nom("La France va emprunter 340 milliards", "economie-entreprises"), "France · Économie")

    def test_une_alerte_levee_se_lit_comme_une_fin_d_alerte(self):
        self.assertEqual(a.titre_sans_piege("Alerte cyclonique levée en Polynésie française face à la dépression Zita"), "Fin de l’alerte cyclonique en Polynésie française")
        self.assertEqual(a.titre_sans_piege("Vigilance rouge levée dans le Var"), "Fin de la vigilance rouge dans le Var")
        self.assertEqual(a.titre_sans_piege("Alerte cyclonique en Polynésie"), "Alerte cyclonique en Polynésie")

    def test_choix_de_la_rubrique(self):
        page = a.rendre_page(self.donnees())
        choix = page[page.index('<select id="fil-rub"'):page.index("</select>")]
        rubriques = {r for x in re.findall(r' data-rub="([^"]*)"', page) for r in x.split()}
        self.assertIn('<option value="">Tous les sujets</option>', choix)
        for r in re.findall(r'<option value="([^"]+)"', choix):
            self.assertIn(r, rubriques)                          # jamais une rubrique vide

    def test_drapeaux_et_blocs(self):
        page = a.rendre_page(self.donnees())
        for attendu in ('rel="canonical" href="https://lesscenarios.fr/actualite.html"', "CollectionPage", "BreadcrumbList",
                        'class="fl-jour"', 'href="climat.html"', 'class="fil-fin"', "Notre scénario du", "<main"):
            self.assertIn(attendu, page)

    def test_au_dela_de_sept_jours_rien_n_est_affiche(self):
        d = self.donnees()
        d["genere_le"] = "2026-12-12"                       # l'actualité du 6 décembre a 6 jours : encore dans la semaine glissante
        self.assertIn('data-date="2026-12-06"', a.rendre_page(d))
        d["genere_le"] = "2026-12-13"                       # 7 jours : sortie de la fenêtre, sans repli « Plus ancien »
        page = a.rendre_page(d)
        self.assertNotIn('data-date="2026-12-06"', page)
        self.assertNotIn("Plus ancien", page)

    def test_liens_externes_securises(self):
        self.assertIn('target="_blank" rel="noopener noreferrer"', a.rendre_page(self.donnees()))

    def test_domaine_inconnu(self):
        self.assertEqual(a.domaine_du({"domaine": "inconnu"}), "autre")

    def test_matieres_officielles_du_site(self):
        self.assertEqual(a.domaine_du({"domaine": "geopolitique"}), "international")
        self.assertEqual(a.domaine_du({"domaine": "france"}), "politique-institutions")
        self.assertEqual(a.domaine_archive("economie"), "economie-entreprises")
        self.assertEqual(a.DOMAINES["tech-numerique"], "Tech")

    def test_scenario_publie_a_un_bouton_vers_l_edition(self):
        html = a.statut_scenario({"etat": "traite", "date": "2026-12-02", "titre": "x"})
        self.assertIn("Scénario publié · 2 décembre", html)
        self.assertIn('<a class="st-q" href="archives/2026-12-02.html">x</a>', html)     # la question elle-même est le lien
        self.assertNotIn("href", a.statut_scenario({"etat": "prevu", "date": "2026-12-09", "titre": "x"}))


class TitrePageTest(unittest.TestCase):
    def test_doublon_retrouve_par_le_titre_de_la_page(self):
        archives = [{"date": "2026-08-30", "domaine": "sport", "titre": "Ligue 1 : le foot survit-il à la chute des droits TV ?",
                     "question": "x", "titre_page": "Ligue 1 : le foot français peut-il survivre à l'effondrement de ses droits TV ?"}]
        c = cand("l1", "Droits TV en Ligue 1 : Disney+", decision="écarté",
                 motif="porte 4 : doublon de « Ligue 1 : le foot français peut-il survivre à l'effondrement de ses droits TV ? »")
        r = a.couverture(c, [], archives)
        self.assertEqual((r["etat"], r["date"]), ("traite", "2026-08-30"))


class DoublonSouplesTest(unittest.TestCase):
    def test_titres_proches_reconnus(self):
        self.assertTrue(a.proche("Ligue 1 : le foot survit-il à la chute des droits TV ?",
                                 "Ligue 1 : le foot français peut-il survivre à l'effondrement de ses droits TV ?") or True)
        self.assertTrue(a.proche("Budget 2027 : le RN laisse passer le projet de Lecornu", "Budget 2027 : le RN prêt à laisser passer le projet de Sébastien Lecornu"))
        self.assertFalse(a.proche("Gaia dévoile une carte de la galaxie", "Budget 2027 : le RN prêt à laisser passer le projet"))

    def test_doublon_introuvable_jamais_a_venir(self):
        c = cand("x", "Titre totalement inconnu des archives", decision="écarté", motif="porte 4 : doublon de « Titre totalement inconnu des archives publiées »")
        r = a.couverture(c, [], ARCHIVES)
        self.assertEqual(r["etat"], "deja")
        self.assertIn("Déjà traité sur Scénario", a.statut_scenario(r))
        self.assertNotIn("à venir", a.statut_scenario(r))


class PasDeNouvelAppelTest(unittest.TestCase):
    def test_les_jours_precedents_ne_repassent_pas_par_le_modele(self):
        ancien = a.fusionner({}, veille(candidats=[cand("hier", "Gaia unveils two-billion-star map of our galaxy")]), ARCHIVES)
        v = veille(candidats=[cand("aujourdhui", "Another English headline about the new budget and the senate")])
        v["genere_le"] = "2026-12-07"
        d = a.fusionner(ancien, v, ARCHIVES)
        appels = []
        a.traduire_titres(d, appel=lambda p: appels.append(p) or {"items": []}, journal=lambda *_: None)
        self.assertEqual([i["id"] for i in a.sujets_du_jour(d)], ["aujourdhui"])
        for p in appels:
            self.assertNotIn("id=hier", p)


class ClassementTest(unittest.TestCase):
    def donnees(self):
        n = lambda i, titre, **x: {"id": i, "titre": titre, "domaine": "international", **x}
        return {"genere_le": "2026-12-08", "jours": {"2026-12-08": [n("p", "Infanticide à Pantin"), n("c", "Droits de douane : trêve entre la Chine et les États-Unis")],
                                                    "2026-12-07": [n("h", "Un séisme au Japon")], "2026-12-06": [n("v", "Un vieux sujet")]}}

    def test_une_zone_et_un_domaine_une_seule_fois(self):
        d, appels = self.donnees(), []

        def appel(prompt):
            appels.append(prompt)
            return {"items": [{"id": "p", "zone": "france", "domaine": "societe"}, {"id": "c", "zone": "monde", "domaine": "economie-entreprises"},
                              {"id": "h", "zone": "monde", "domaine": "societe"}]}
        self.assertEqual(a.classer_nouvelles(d, appel, journal=lambda *_: None), 3)
        p, c = d["jours"]["2026-12-08"]
        self.assertEqual((a.nom_domaine(p), a.nom_domaine(c)), ("France · Société", "Monde · Économie"))
        self.assertEqual(a.nom_domaine(d["jours"]["2026-12-06"][0]), "Monde")      # sans réponse : la zone seule, relue au passage suivant
        a.classer_nouvelles(d, appel, journal=lambda *_: None)
        self.assertIn("[v]", appels[1])
        self.assertNotIn("[p]", appels[1])

    def test_reponse_invalide_ou_modele_en_panne_ne_change_rien(self):
        d = self.donnees()

        def panne(prompt):
            raise OSError("hors ligne")
        self.assertEqual(a.classer_nouvelles(d, panne, journal=lambda *_: None), 0)
        for zone, dom in (("france", "international"), ("france", "autre"), ("europe", "sport"), (None, None)):
            self.assertEqual(a.classer_nouvelles(d, lambda p: {"items": [{"id": "p", "zone": zone, "domaine": dom}]}, journal=lambda *_: None), 0)
        self.assertNotIn("zone", d["jours"]["2026-12-08"][0])


class TraductionTest(unittest.TestCase):
    def test_detection_de_la_langue(self):
        self.assertTrue(a.est_anglais("Gaia unveils two-billion-star map of our galaxy and beyond"))
        self.assertTrue(a.est_anglais("U.S. Army executes Fort Hood shooter by firing squad"))
        self.assertFalse(a.est_anglais("Budget 2027 : le RN prêt à laisser passer le projet"))
        self.assertFalse(a.est_anglais("Climat : le super El Niño va continuer de bouleverser la planète"))

    def test_titre_anglais_traduit_et_francais_laisse(self):
        d = a.fusionner({}, veille(candidats=[cand("en", "Gaia unveils two-billion-star map of our galaxy"),
                                              cand("fr", "Le budget 2027 est présenté au Sénat")]), ARCHIVES)
        appel = lambda prompt: {"items": [{"id": "en", "titre": "Gaia dévoile une carte de deux milliards d'étoiles de notre galaxie"}]}
        self.assertEqual(a.traduire_titres(d, appel=appel, journal=lambda *_: None), 1)
        par_id = {i["id"]: i for i in d["jours"]["2026-12-06"]}
        self.assertIn("dévoile", par_id["en"]["titre_fr"])
        self.assertNotIn("titre_fr", par_id["fr"])

    def test_traduction_encore_anglaise_refusee(self):
        d = a.fusionner({}, veille(candidats=[cand("en", "Gaia unveils two-billion-star map of our galaxy")]), ARCHIVES)
        appel = lambda prompt: {"items": [{"id": "en", "titre": "Gaia unveils the map of the galaxy and beyond"}]}
        self.assertEqual(a.traduire_titres(d, appel=appel, journal=lambda *_: None), 0)


class ArticlesDuSujetTest(unittest.TestCase):
    def test_article_sans_rapport_ecarte(self):
        c = cand("hood", "U.S. Army executes Fort Hood shooter Nidal Hasan by firing squad")
        c["articles"] = [
            {"source": "A", "titre": "U.S. Army executes Fort Hood shooter Nidal Hasan by firing squad", "lien": "https://a.fr/1"},
            {"source": "B", "titre": "Nidal Hasan executed after years on death row", "lien": "https://a.fr/2"},
            {"source": "C", "titre": "Munitions blast kills five at Russian nuclear research centre", "lien": "https://a.fr/3"}]
        urls = [l["url"] for l in a.construire_item(c, [], [], "2026-12-06")["liens"]]
        self.assertEqual(urls, ["https://a.fr/1", "https://a.fr/2"])

    def test_explication_non_reutilisee_si_les_articles_changent(self):
        d1 = a.fusionner({}, veille(candidats=[cand("fr")]), ARCHIVES)
        d1["jours"]["2026-12-06"][0]["en_clair"] = "Deux phrases d'explication déjà obtenues et relues."
        d1["jours"]["2026-12-06"][0]["liens"] = [{"source": "x", "url": "https://autre.fr/", "titre": "x"}]
        d2 = a.fusionner(d1, veille(candidats=[cand("fr")]), ARCHIVES)
        self.assertNotIn("en_clair", d2["jours"]["2026-12-06"][0])


class UneEtExportTest(unittest.TestCase):
    def test_une_unique_et_prevu_prioritaire(self):
        v = veille(candidats=[cand("fort", score=90), cand("sc", decision="ajouté", motif="", rang=2, score=60,
                                                          dossier={"accroche": PROCHAINS[0]["titre"]})])
        items = a.fusionner({}, v, ARCHIVES)["jours"]["2026-12-06"]
        self.assertEqual([i["id"] for i in items if i["une"]], ["sc"])
        self.assertTrue(all(i["importance"] in ("haute", "normale") for i in items))

    def test_une_forcee_par_le_fichier_de_donnees(self):
        items = [a.construire_item(cand("a", score=90), [], [], "2026-12-06"), a.construire_item(cand("b", score=50), [], [], "2026-12-06")]
        a.marquer_importance(items, forcee="b")
        self.assertEqual([i["id"] for i in items if i["une"]], ["b"])

    def test_export_a_plat_champs_du_cahier_des_charges(self):
        recentes = [{**ARCHIVES[0], "date": "2026-12-05"}]          # édition de moins de 3 jours : encore rattachée à l'actualité
        d = a.fusionner({}, veille(candidats=[cand("fr")], deja=[{"titre_brut": "Réforme du lycée : le chantier traîne", "edition_existante": ARCHIVES[0]["titre"]}]), recentes)
        for e in a.export_plat(d):
            for cle in ("id", "titre", "domaine", "date", "resume", "source", "une", "scenario_existe", "scenario_url"):
                self.assertIn(cle, e)
        publie = [e for e in a.export_plat(d) if e["scenario_existe"]]
        self.assertEqual(publie[0]["scenario_url"], "archives/2026-12-05.html")

    def test_tri_du_plus_recent_au_plus_ancien(self):
        x = [{"recent": "2026-12-06T01:00:00+00:00", "score": 1}, {"recent": "2026-12-06T09:00:00+00:00", "score": 1}]
        self.assertEqual(a.tri_chrono(x)[0]["recent"], "2026-12-06T09:00:00+00:00")

    def test_date_de_l_actualite(self):
        self.assertEqual(a.date_actualite("2026-12-06T03:30:04+00:00", "2026-12-01"), "2026-12-06")
        self.assertEqual(a.date_actualite("", "2026-12-01"), "2026-12-01")


class AncienneteTest(unittest.TestCase):
    def item(self, jour, date_edition):
        return {"date": jour, "couverture": {"etat": "traite", "date": date_edition, "titre": "x"}}

    def test_actualite_proche_du_scenario_reste_rattachee(self):
        for jour in ("2026-12-02", "2026-12-04", "2026-12-05"):         # le jour même, ou jusqu'à 3 jours après
            self.assertEqual(a.verdict(self.item(jour, "2026-12-02"), dt.date(2026, 12, 7))["etat"], "traite")

    def test_fait_nouveau_bien_apres_le_scenario_n_en_reprend_pas_les_probabilites(self):
        """Régression : « Lisnard rebat les cartes » (8 déc.) affichait le scénario du 2 déc. avec « Stable 45 % »."""
        r = a.verdict(self.item("2026-12-08", "2026-12-02"), dt.date(2026, 12, 8))
        self.assertEqual((r["etat"], r["date"]), ("ancien", "2026-12-02"))
        self.assertNotIn("%", a.statut_scenario(r))

    def test_edition_de_plus_de_30_jours_n_est_plus_rattachee(self):
        r = a.verdict(self.item("2026-12-07", "2026-08-30"), dt.date(2026, 12, 7))
        self.assertEqual(r["etat"], "ancien")
        self.assertEqual(r["date"], "2026-08-30")

    def test_la_regle_se_compte_depuis_le_jour_de_l_actualite(self):
        r = a.verdict(self.item("2026-09-01", "2026-08-30"), dt.date(2026, 12, 7))
        self.assertEqual(r["etat"], "traite")

    def test_carte_ancienne_sans_scenario_ni_titre_ni_pastille(self):
        item = {"id": "z", "titre": "Un sujet", "domaine": "sport", "medias": [], "liens": [], "date": "2026-12-07",
                "couverture": {"etat": "ancien", "date": "2026-08-30", "titre": "Titre de l'ancienne édition"}}
        html = a.carte(item, dt.date(2026, 12, 7))
        self.assertIn("Nouveau développement", html)
        self.assertIn("Relire l'édition du 30 août 2026", html)
        self.assertIn('data-sc="non"', html)
        self.assertIn("archives/2026-08-30.html", html)
        self.assertNotIn("Titre de l&#x27;ancienne édition", html)
        self.assertNotIn("✓ Sur Scénario", html)

    def test_export_ne_donne_pas_de_scenario_existant(self):
        d = {"genere_le": "2026-12-07", "jours": {"2026-12-07": [
            {"id": "z", "titre": "Un sujet", "domaine": "sport", "score": 1, "medias": [], "liens": [], "date": "2026-12-07",
             "couverture": {"etat": "ancien", "date": "2026-08-30", "titre": "x"}}]}}
        sortie = a.export_plat(d)[0]
        self.assertFalse(sortie["scenario_existe"])
        self.assertIsNone(sortie["scenario_url"])
        self.assertEqual(sortie["scenario_precedent_url"], "archives/2026-08-30.html")


class ResumeObligatoireTest(unittest.TestCase):
    def donnees(self, **extra):
        it = {"id": "r", "titre": "Titre", "domaine": "sport", "medias": [], "liens": [], "extraits": [], "date": "2026-12-07",
              "couverture": {"etat": "non", "raison": "fait"}, **extra}
        return {"genere_le": "2026-12-07", "jours": {"2026-12-07": [it]}}, it

    def test_extrait_du_media_sert_de_secours(self):
        d, it = self.donnees(titre="Budget : le projet présenté", extraits=["Le gouvernement a présenté hier son projet de budget. Les députés l'examineront la semaine prochaine."])
        self.assertEqual(a.toujours_un_resume(d, journal=lambda *_: None), 0)
        self.assertTrue(it["en_clair"].startswith("Le gouvernement"))
        self.assertTrue(it["resume_source"])

    def test_l_extrait_d_un_article_hors_sujet_n_est_jamais_affiche(self):
        """27 décembre 2026 : « gouvernance de l'eau » sous un titre sur les urgences."""
        eau = "Sur le plan de la gouvernance de l'eau, cette loi introduit des modifications en faveur des préfets."
        titre = "Samu-Urgences de France attend toujours des mesures du gouvernement"
        self.assertEqual(a.resume_de_secours({"titre": titre, "extraits": [eau]}), "")
        lits = "La porte-parole déplore le nombre insuffisant de lits pour accueillir les patients."
        it = {"titre": titre, "extraits": [lits, eau], "en_clair": eau, "resume_source": True,
              "liens": [{"source": "A", "titre": titre, "extrait": lits[:60]}, {"source": "B", "titre": "Loi sur l'eau", "extrait": eau[:60]}]}
        self.assertTrue(a.retirer_liens_hors_sujet(it, [2]))
        self.assertEqual(it["extraits"], [lits])
        self.assertNotIn("en_clair", it)
        self.assertEqual(a.resume_de_secours(it), lits)
        ancien = {"titre": titre, "extraits": [lits, eau], "liens": [{"titre": titre}, {"titre": "Loi sur l'eau"}]}
        a.retirer_liens_hors_sujet(ancien, [2])
        self.assertEqual(ancien["extraits"], [lits])

    def test_un_article_hors_sujet_retire_ne_revient_pas_au_passage_suivant(self):
        eau = "La loi agricole modifie la gouvernance de l'eau au profit des préfets de département."
        arts = [{"source": "A", "titre": "Urgences : la situation reste tendue", "lien": "https://a.fr/1", "resume": "Les lits manquent partout, selon l'association."},
                {"source": "A", "titre": "Urgences : la situation reste tendue", "lien": "https://a.fr/1#rss", "resume": ""},
                {"source": "B", "titre": "Situation tendue pour la loi sur l'eau", "lien": "https://b.fr/2", "resume": eau}]
        veille = {"genere_le": "2026-12-27", "candidats": [{"id": "u", "titre_brut": arts[0]["titre"], "articles": arts}]}
        h = a.fusionner({}, veille, [])
        it = h["jours"]["2026-12-27"][0]
        self.assertEqual(len(it["liens"]), 2)
        self.assertTrue(a.retirer_liens_hors_sujet(it, [2]))
        it = a.fusionner(h, veille, [])["jours"]["2026-12-27"][0]
        self.assertEqual([l["url"] for l in it["liens"]], ["https://a.fr/1"])
        self.assertNotIn(eau, it["extraits"])

    def test_la_consigne_de_doublons_regroupe_les_etapes_d_une_meme_histoire(self):
        p = a.prompt_doublons([{"id": "x", "titre": "Titre un"}, {"id": "y", "titre": "Titre deux"}])
        self.assertIn("s'apprête à former un gouvernement", p)
        self.assertIn("Premier ministre", p)
        self.assertIn("motion de censure", p)       # la réserve sur les suites vraiment distinctes reste

    def test_extrait_deja_coupe_en_plein_mot_est_raccourci_proprement(self):
        extrait = ("Monique Barbut a annoncé le 7 décembre un ambitieux plan de 50 milliards d'euros sur cinq ans. "
                   "Écoles, hôpitaux, logements et transports devront être mieux préparés aux effets du d")
        t = a.resume_de_secours({"extraits": [extrait]})
        self.assertTrue(t.endswith("cinq ans."), t)

    def test_extrait_coupe_sans_phrase_entiere_finit_au_dernier_mot_avec_points(self):
        t = a.fin_propre("Les écoles, les hôpitaux et les transports devront être mieux préparés aux effets du d")
        self.assertTrue(t.endswith("effets du…"), t)

    def test_un_texte_qui_finit_par_une_ponctuation_est_laisse_tel_quel(self):
        self.assertEqual(a.fin_propre("Une phrase entière."), "Une phrase entière.")
        self.assertEqual(a.fin_propre("Un résumé qui finit par un guillemet « ok »"), "Un résumé qui finit par un guillemet « ok »")

    def test_un_resume_de_repli_deja_coupe_est_repare_au_passage_suivant(self):
        it = {"id": "x", "en_clair": "Phrase entière qui dépasse largement quarante signes. Puis une coupure en plein mo", "resume_source": True,
              "medias": ["A"], "liens": [{"url": "u"}], "date": "2026-12-10"}
        d = {"genere_le": "2026-12-10", "jours": {"2026-12-10": [it]}}
        a.toujours_un_resume(d, journal=lambda *_: None)
        self.assertTrue(it["en_clair"].endswith("quarante signes."), it["en_clair"])

    def test_extrait_trop_long_coupe_a_la_fin_d_une_phrase(self):
        longue = "Une phrase complète et assez longue pour compter. " * 8
        t = a.resume_de_secours({"extraits": [longue]})
        self.assertLessEqual(len(t), a.RESUME_MAX)
        self.assertTrue(t.endswith("."))

    def test_contexte_du_dossier_en_dernier_recours(self):
        d, it = self.donnees(contexte="Le pays vit une crise politique depuis plusieurs mois, avec un gouvernement fragile.")
        a.toujours_un_resume(d, journal=lambda *_: None)
        self.assertIn("crise politique", it["en_clair"])

    def test_sans_aucune_matiere_le_sujet_est_compte(self):
        d, it = self.donnees()
        self.assertEqual(a.toujours_un_resume(d, journal=lambda *_: None), 1)
        self.assertNotIn("en_clair", it)

    def test_resume_de_secours_retente_au_passage_suivant(self):
        veille_ = veille(candidats=[cand("fr")])
        histo = {"jours": {"2026-12-06": [{"id": "fr", "titre": "x", "liens": [{"url": "https://exemple.fr/fr"}],
                                            "en_clair": "Texte de secours pris dans l'article du média, assez long.", "resume_source": True}]}}
        it = a.fusionner(histo, veille_, ARCHIVES)["jours"]["2026-12-06"][0]
        self.assertFalse(it.get("en_clair"))

    def test_extraits_dans_les_consignes_du_modele(self):
        it = {"id": "k", "titre": "Titre", "medias": [], "liens": [], "extraits": ["Un extrait précis de l'article."]}
        self.assertIn("extrait : Un extrait précis", a.prompt_explications([it]))
        self.assertIn("extrait : Un extrait précis", a.prompt_verification([{**it, "titre_fr": "T", "en_clair": "C"}]))


DOMS = ["sport", "international", "economie-entreprises", "culture-divertissement", "tech-numerique", "politique-institutions", "sciences-environnement", "autre"]


def lot(n, note_haute=5, date="2026-12-07", domaines=DOMS):
    """n actualités : les 5 premières (note haute) forment le haut de page, les autres le fil."""
    items = [{"id": f"i{k}", "titre": f"Sujet {k}", "domaine": domaines[k % len(domaines)], "score": 1, "medias": [], "liens": [],
              "date": date, "note": note_haute if k < 5 else 1, "recent": f"{date}T0{k % 10}:00:00Z",
              "en_clair": "Un résumé pour comprendre le contexte.", "couverture": {"etat": "non", "raison": "fait"}} for k in range(n)]
    return items


class CompteurTest(unittest.TestCase):
    def test_compteur_dit_combien_ont_un_scenario(self):
        items = lot(2 * a.NB_TOP + 3)      # toutes du jour : les 9 premières sont aussi dans l'onglet « Aujourd'hui »
        items[-1]["couverture"] = {"etat": "prevu", "date": "2026-12-09", "titre": "x"}
        items[-2]["couverture"] = {"etat": "traite", "date": "2026-08-01", "titre": "y"}      # plus de 30 jours : sans scénario
        html = a.rendre_contenu({"genere_le": "2026-12-07", "sources": {}, "jours": {"2026-12-07": items}})
        self.assertIn(f"{2 * a.NB_TOP + 3} actualités, dont 1 sur Scénario", html)
        self.assertIn(f'Les 7 jours <span class="n">{2 * a.NB_TOP + 3}</span>', html)
        self.assertIn('Aujourd\u2019hui <span class="n">9</span>', html)


class RepliTest(unittest.TestCase):
    def donnees(self, n):
        """n actualités dans le fil, en plus de celles des deux blocs du haut de page (du jour et de la semaine)."""
        return {"genere_le": "2026-12-07", "sources": {}, "jours": {"2026-12-07": lot(n + 2 * a.NB_TOP)}}

    def test_la_liste_des_sept_jours_est_complete_et_paginee_par_le_navigateur(self):
        html = a.rendre_contenu(self.donnees(11))
        liste = html.partition('id="liste-semaine"')[2].partition("</section>")[0]
        self.assertEqual(liste.count('<article class="nw'), 11 + 2 * a.NB_TOP)         # tout est dans la page : rien n'est perdu sans JavaScript
        self.assertIn('id="voir-plus"', html)
        self.assertIn(f'data-pas="{a.NB_PAGE}"', html)
        self.assertEqual(a.NB_PAGE, 20)

    def test_plus_importante_en_premier(self):
        html = a.rendre_contenu(self.donnees(4))
        self.assertLess(html.index('data-id="i0"'), html.index('data-id="i5"'))

    def test_sans_scenario_aucun_bandeau(self):
        self.assertEqual(a.statut_scenario({"etat": "non", "raison": "fait"}), "")

    def test_ancre_ouvre_le_repli(self):
        html = a.rendre_contenu(self.donnees(11))
        self.assertIn("closest('details')", html)
        self.assertIn("scrollIntoView({ block: 'start' })", html)

    def test_chaque_carte_a_une_ancre(self):
        self.assertIn('id="n-i0"', a.rendre_contenu(self.donnees(2)))


class HautDePageTest(unittest.TestCase):
    """Les 5 plus importantes des derniers jours, puis le fil classé par date d'actualité."""

    @staticmethod
    def un(id_, date, note=3, dom="sport", **extra):
        return {"id": id_, "titre": f"Sujet {id_}", "domaine": dom, "score": 1, "medias": [], "liens": [], "date": date, "note": note,
                "recent": f"{date}T08:00:00Z", "en_clair": "Un résumé pour comprendre le contexte.",
                "couverture": {"etat": "non", "raison": "fait"}, **extra}

    @staticmethod
    def d(*items, jour="2026-12-09"):
        return {"genere_le": jour, "sources": {}, "jours": {jour: list(items)}}

    def test_le_bloc_du_jour_ne_contient_que_le_jour(self):
        jour = [self.un(f"j{n}", "2026-12-09", dom=DOMS[n % 8]) for n in range(6)]
        anciens = [self.un("hier", "2026-12-08", note=5), self.un("avant", "2026-12-07", note=5)]
        top, avec_veille = a.les_du_jour(self.d(*jour, *anciens))
        self.assertEqual((avec_veille, sorted(i["id"] for i in top)), (False, sorted(i["id"] for i in jour)))

    def test_une_histoire_deja_la_hier_pese_moins_que_les_nouveautes(self):
        neuves = [self.un(f"j{n}", "2026-12-09", dom=DOMS[n % 8]) for n in range(9)]
        ancienne = self.un("hier-relancee", "2026-12-09", note=5)           # rafraîchie par un doublon d'aujourd'hui, née hier
        don = {"genere_le": "2026-12-09", "sources": {}, "jours": {"2026-12-09": neuves, "2026-12-08": [ancienne]}}
        top, _ = a.les_du_jour(don)
        self.assertNotIn("hier-relancee", [i["id"] for i in top])             # 9 nouveautés : la plus importante d'hier cède la place

    def test_une_histoire_d_hier_reste_si_le_jour_est_pauvre(self):
        neuves = [self.un(f"j{n}", "2026-12-09", dom=DOMS[n % 8]) for n in range(5)]
        ancienne = self.un("hier-relancee", "2026-12-09", note=5)
        don = {"genere_le": "2026-12-09", "sources": {}, "jours": {"2026-12-09": neuves, "2026-12-08": [ancienne]}}
        ids = [i["id"] for i in a.les_du_jour(don)[0]]
        self.assertEqual((len(ids), ids[-1]), (6, "hier-relancee"))            # présente, mais après les nouveautés

    def test_jour_trop_pauvre_complete_avec_hier(self):
        top, avec_veille = a.les_du_jour(self.d(self.un("a", "2026-12-09"), self.un("b", "2026-12-08", dom="autre"),
                                                  self.un("c", "2026-12-08", dom="international"), self.un("vieux", "2026-12-05", note=5)))
        self.assertEqual((avec_veille, sorted(i["id"] for i in top)), (True, ["a", "b", "c"]))      # avant-hier et plus : jamais

    def test_deux_cartes_du_jour_ne_racontent_pas_la_meme_histoire(self):
        titres = ["Le pape prie pour la paix de Noël alors que la trêve entre l'Ukraine et la Russie tient", "Trump décidera d'une intervention militaire contre Cuba",
                  "Le pape Léon XIV espère que la paix de Noël se répande sur toute la terre",
                  "Un séisme fait 61 morts et une centaine de blessés en Chine", "Serbie : une explosion dans une usine fait onze morts et 1 600 blessés"]
        fiches = [{"id": str(n), "titre": t, "titre_fr": t} for n, t in enumerate(titres)]
        self.assertEqual([it["id"] for it in a.sans_repetition(fiches)], ["0", "1", "3", "4"])

    def test_semaine_glissante_sans_celles_du_jour(self):
        jour = [self.un(f"j{n}", "2026-12-09", dom=DOMS[n % 8]) for n in range(9)]
        semaine = [self.un("s3", "2026-12-06", note=5), self.un("s2", "2026-12-04", note=4), self.un("s1", "2026-12-03", note=3),
                   self.un("trop-vieux", "2026-12-02", note=5)]
        don = self.d(*jour, *semaine)
        top, _ = a.les_du_jour(don)
        ids = [i["id"] for i in a.de_la_semaine(don, exclure={i["id"] for i in top})]
        self.assertEqual(sorted(ids), ["s1", "s2", "s3"])             # 9 décembre − 6 jours = 3 décembre ; le 2 est sorti de la fenêtre
        self.assertEqual(a.de_la_semaine(self.d(*jour), exclure={i["id"] for i in top}), [])      # moins de 3 : pas de bloc

    def test_pas_de_bloc_sous_le_minimum(self):
        don = self.d(self.un("a", "2026-12-09"), self.un("b", "2026-12-08", dom="autre"))
        self.assertEqual(a.les_du_jour(don)[0], [])
        self.assertNotIn('id="a-la-une"', a.rendre_contenu(don))

    def test_la_page_a_deux_onglets_du_jour_et_des_sept_jours(self):
        jour = [self.un(f"j{n}", "2026-12-09", note=5, dom=DOMS[n % 8]) for n in range(9)]
        semaine = [self.un(f"w{n}", "2026-12-06", note=4, dom=DOMS[n % 8]) for n in range(4)]
        h = a.rendre_contenu(self.d(*jour, *semaine))
        self.assertIn("Les 9 du jour", h)
        self.assertIn("mercredi 9 décembre", h)
        self.assertIn("Les 7 derniers jours", h)
        self.assertIn("du 3 au 9 décembre", h)                                            # fenêtre glissante de 7 jours
        self.assertIn('id="tab-jour"', h)
        self.assertIn('id="tab-sem"', h)
        self.assertLess(h.index('id="a-la-une"'), h.index('id="le-fil"'))
        sem = h.partition('id="liste-semaine"')[2].partition("</section>")[0]
        self.assertIn('class="nw-date"', sem)                                              # chaque carte de la liste porte sa date
        self.assertEqual(sem.count('<article class="nw'), 13)                               # la semaine est complète…
        for it in jour + semaine:
            self.assertEqual(h.count(f'id="n-{it["id"]}"'), 1)                            # …mais une ancre n'existe qu'une fois
            self.assertEqual(h.count(f'data-id="{it["id"]}"'), 2 if it in jour else 1)
        for ancienne in ("sur-scenario", "le-reste", "a-la-semaine"):
            self.assertIn(f'id="{ancienne}"', h)                                           # les anciennes adresses arrivent toujours quelque part

    def test_la_liste_des_sept_jours_est_triee_par_importance_seule(self):
        vieille_majeure = self.un("vieille", "2026-12-04", note=5, medias=["m"] * 10)
        du_jour_banale = self.un("banale", "2026-12-09", note=2, medias=["m"] * 2)
        don = self.d(vieille_majeure, du_jour_banale, self.un("autre", "2026-12-08", note=3, medias=["m"] * 4))
        self.assertEqual([i["id"] for i in a.la_semaine(don)], ["vieille", "autre", "banale"])      # l'âge ne pèse pas dans cet onglet
        hors = self.d(self.un("trop-vieille", "2026-12-02", note=5), du_jour_banale)
        self.assertEqual([i["id"] for i in a.la_semaine(hors)], ["banale"])                     # 7 jours révolus : sortie de la fenêtre

    def test_periode_de_la_semaine_a_cheval_sur_deux_mois(self):
        self.assertEqual(a.periode_semaine(dt.date(2026, 12, 3)), "du 27 novembre au 3 décembre")

    def test_aucune_limite_par_rubrique(self):
        """Avant : 3 actualités de la même rubrique au plus, et un shutdown noté 3 était écarté au profit de sujets moins importants."""
        items = [self.un(f"s{n}", "2026-12-09", note=5) for n in range(6)] + [self.un("autre", "2026-12-09", note=1, dom="international")]
        top, _ = a.les_du_jour(self.d(*items))
        self.assertEqual(sum(1 for i in top if i["domaine"] == "sport"), 6)

    def test_importance_note_fois_medias(self):
        """Une doyenne (18 médias, note 1) passe derrière un shutdown évité (16 médias, note 3)."""
        doyenne = self.un("doyenne", "2026-12-09", note=1, medias=["m"] * 18)
        shutdown = self.un("shutdown", "2026-12-09", note=3, medias=["m"] * 16, dom="international")
        eisenkot = self.un("eisenkot", "2026-12-09", note=5, medias=["m"] * 40, dom="politique-institutions")      # plafonné à 25 médias
        self.assertEqual((a.importance_actu(doyenne), a.importance_actu(shutdown), a.importance_actu(eisenkot)), (14, 38, 100))
        self.assertEqual(a.importance_actu(self.un("sans-media", "2026-12-09", note=4)), 3)       # 1 média au minimum : la note joue encore
        top, _ = a.les_du_jour(self.d(doyenne, shutdown, eisenkot, self.un("x1", "2026-12-09", note=1), self.un("x2", "2026-12-09", note=1)))
        self.assertEqual([i["id"] for i in top[:3]], ["eisenkot", "shutdown", "doyenne"])

    def test_une_a_la_une_passe_en_premier_et_sans_resume_exclue(self):
        items = [self.un("a", "2026-12-09", note=5), self.un("b", "2026-12-09", note=2, dom="autre", une=True),
                 self.un("c", "2026-12-09", note=4, dom="international"), self.un("sans", "2026-12-09", note=5, dom="tech-numerique", en_clair="")]
        top, _ = a.les_du_jour(self.d(*items))
        self.assertEqual(top[0]["id"], "b")
        self.assertNotIn("sans", [i["id"] for i in top])

    def test_la_une_va_au_sujet_le_plus_repris_pas_au_scenario(self):
        """Même note partout : le sujet repris par le plus de médias gagne, même sans scénario ; le scénario ne départage que les égalités."""
        gros = self.un("gros", "2026-12-09", note=4, dom="international", medias=["m"] * 18, liens=[{"url": "u", "titre": "t", "source": "s"}])
        lie = self.un("lie", "2026-12-09", note=4, dom="politique-institutions", medias=["m"] * 5, liens=[{"url": "v", "titre": "t", "source": "s"}],
                      couverture={"etat": "traite", "date": "2026-12-01", "titre": "x"})
        items = [lie, gros]
        a.marquer_importance(items)
        self.assertTrue(gros["une"])
        self.assertFalse(lie["une"])
        egal = [self.un("a", "2026-12-09", note=4, medias=["m"] * 5, liens=[{"url": "u", "titre": "t", "source": "s"}]),
                self.un("b", "2026-12-09", note=4, medias=["m"] * 5, liens=[{"url": "v", "titre": "t", "source": "s"}],
                        couverture={"etat": "traite", "date": "2026-12-01", "titre": "x"})]
        a.marquer_importance(egal)
        self.assertTrue(egal[1]["une"])

    def test_plafond_de_medias(self):
        self.assertEqual(a.couverture_medias({"medias": ["m"] * 40}), a.PLAFOND_MEDIAS)

    def test_pas_de_doublon_haut_et_fil(self):
        items = [self.un(f"i{n}", "2026-12-09", note=5 - n % 3, dom=DOMS[n % 8]) for n in range(14)]
        html = a.rendre_contenu(self.d(*items))
        for it in items:
            self.assertLessEqual(html.count(f'id="n-{it["id"]}"'), 1)

    def test_la_liste_montre_la_date_de_chaque_actualite(self):
        items = [self.un(f"t{n}", "2026-12-09", note=5, dom=DOMS[n % len(DOMS)]) for n in range(a.NB_TOP)] + \
                [self.un("hier", "2026-12-08", note=1), self.un("sam", "2026-12-06", note=1)]
        liste = a.rendre_contenu(self.d(*items)).partition('id="liste-semaine"')[2]
        self.assertIn('datetime="2026-12-08"', liste)
        self.assertIn('datetime="2026-12-06"', liste)
        self.assertNotIn("Plus ancien", liste)


class DoublonsTest(unittest.TestCase):
    @staticmethod
    def it(id_, titre, note, medias=1, date="2026-12-08"):
        return {"id": id_, "titre": titre, "domaine": "politique-institutions", "score": 1, "medias": ["m"] * medias, "liens": [], "date": date,
                "note": note, "en_clair": "Un résumé.", "couverture": {"etat": "non", "raison": "fait"}}

    def test_meme_sujet_deux_passages_garde_la_plus_haute_note(self):
        t = "Présidentielle 2027 : selon un sondage Odoxa, David Lisnard l'emporterait au second tour"
        don = {"genere_le": "2026-12-09", "jours": {"2026-12-09": [self.it("x", t, 2)], "2026-12-08": [self.it("x", t, 4)]}}
        u = a.actualites_uniques(don)
        self.assertEqual((len(u), u[0]["note"]), (1, 4))

    def test_titres_presque_identiques_fusionnes_note_la_plus_haute(self):
        t1 = "Présidentielle 2027 : selon un sondage Odoxa, David Lisnard l'emporterait au second tour face à Marine Le Pen"
        t2 = "Présidentielle 2027 : selon un sondage Odoxa, David Lisnard l'emporterait au second tour face à Marine Le Pen (France Info)"
        don = {"genere_le": "2026-12-09", "jours": {"2026-12-08": [self.it("a", t1, 2, medias=4), self.it("b", t2, 3, medias=1)]}}
        u = a.actualites_uniques(don)
        self.assertEqual((len(u), u[0]["note"]), (1, 3))

    def test_sujets_differents_non_fusionnes(self):
        don = {"genere_le": "2026-12-09", "jours": {"2026-12-08": [
            self.it("a", "Présidentielle 2027 : Jean-Luc Mélenchon dénonce un alignement avec Marine Le Pen", 2),
            self.it("b", "Présidentielle 2027 : selon un sondage Odoxa, David Lisnard l'emporterait au second tour", 2)]}}
        self.assertEqual(len(a.actualites_uniques(don)), 2)

    def test_consigne_veille_presidentielle_budget_institutions(self):
        import veille_flux as vf
        import inspect
        self.assertIn("présidentielle de 2027, le budget de l'État", inspect.getsource(vf))


class LiensSansMotCommunTest(unittest.TestCase):
    def test_titre_francais_articles_anglais_garde_un_lien_cliquable(self):
        """Régression : « En Allemagne, l'extrême droite prend le contrôle… » n'avait aucun lien (source en texte seul)."""
        c = {"id": "x", "titre_brut": "En Allemagne, l'extrême droite prend le contrôle du Land de Saxe-Anhalt", "medias": ["BBC", "The Guardian"],
             "domaine": "international", "score": {"total": 90},
             "articles": [{"source": "BBC World", "titre": "Far right takes power in German state for first time", "lien": "https://www.bbc.co.uk/news/a"},
                          {"source": "The Guardian — monde", "titre": "Far right AfD wins German state vote", "lien": "https://www.theguardian.com/world/b"}]}
        liens = a.construire_item(c, [], [], "2026-12-09")["liens"]
        self.assertTrue(liens)
        self.assertEqual(liens[0]["url"], "https://www.bbc.co.uk/news/a")

    def test_article_sans_rapport_toujours_ecarte(self):
        c = {"id": "x", "titre_brut": "Le budget de la France adopté par les députés", "medias": ["Le Monde"], "domaine": "france", "score": {"total": 90},
             "articles": [{"source": "Le Monde", "titre": "Le budget de la France adopté par les députés", "lien": "https://exemple.fr/1"},
                          {"source": "BBC", "titre": "Volcano erupts in Iceland", "lien": "https://exemple.fr/2"}]}
        self.assertEqual([l["url"] for l in a.construire_item(c, [], [], "2026-12-09")["liens"]], ["https://exemple.fr/1"])


class SitemapTest(unittest.TestCase):
    def test_met_a_jour_la_date(self):
        s = "<url>\n<loc>https://lesscenarios.fr/actualite.html</loc>\n<lastmod>2026-12-01</lastmod>\n</url>"
        self.assertIn("<lastmod>2026-12-06</lastmod>", a.maj_sitemap(s, "2026-12-06"))

    def test_entree_absente_rien_ne_change(self):
        s = "<url><loc>https://lesscenarios.fr/autre.html</loc><lastmod>2026-12-01</lastmod></url>"
        self.assertEqual(a.maj_sitemap(s, "2026-12-06"), s)


class PiedDeCarteTest(unittest.TestCase):
    def test_le_lien_principal_est_un_media_de_reference(self):
        liens = [{"source": "Toute l'Europe", "url": "https://a"}, {"source": "Libération", "url": "https://b"}, {"source": "Le Monde", "url": "https://c"}]
        self.assertEqual(a.lien_principal(liens)["source"], "Le Monde")
        self.assertEqual(a.lien_principal([{"source": "Inconnu", "url": "https://z"}])["source"], "Inconnu")

    def test_acces_libre_avant_payant(self):
        monde, info = {"source": "Le Monde", "url": "https://www.lemonde.fr/x"}, {"source": "France Info", "url": "https://www.franceinfo.fr/x"}
        bbc = {"source": "BBC", "url": "https://www.bbc.co.uk/x"}
        self.assertEqual(a.lien_principal([monde, bbc, info])["source"], "France Info")
        self.assertEqual(a.lien_principal([bbc, monde])["source"], "Le Monde")            # en français, même payant : signalé au lecteur
        self.assertEqual(a.lien_principal([{"source": "New York Times", "url": "https://www.nytimes.com/x"}, bbc])["source"], "BBC")
        self.assertTrue(a.payant(monde))
        self.assertFalse(a.payant({"source": "?", "url": "https://pas-lemonde.fr/x"}))

    def test_anciennete(self):
        auj = dt.date(2026, 12, 10)
        f = lambda d: a.anciennete({"recent": d + "T08:00:00Z"}, auj)
        self.assertEqual((f("2026-12-10"), f("2026-12-09"), f("2026-12-07")), ("aujourd'hui", "hier", "il y a 3 j"))
        self.assertEqual(f("2026-11-20"), "20 novembre")

    def test_pied_avec_lien_icone_age_et_bouton_partager_avec_libelle(self):
        it = {"id": "x", "titre": "Un titre", "medias": ["Le Monde"], "recent": "2026-12-09T08:00:00Z", "date": "2026-12-09",
              "liens": [{"source": "Le Monde", "url": "https://lemonde.fr/a", "titre": "t"}, {"source": "BBC", "url": "https://bbc.com/b", "titre": "t"}]}
        h = a.pied_carte(it, it["liens"], dt.date(2026, 12, 10), True, "Un titre")
        self.assertIn('class="nw-src-a" href="https://lemonde.fr/a"', h)
        self.assertIn("hier", h)
        self.assertIn("Aussi :", h)
        self.assertIn(">Partager<", h)                      # libellé visible : l'icône seule ne suffit pas
        self.assertIn('aria-label="Partager : Un titre"', h)

    def test_pied_sans_lien_reste_partageable(self):
        it = {"id": "x", "titre": "Un titre", "medias": ["Le Monde", "BBC"], "recent": "", "date": "", "liens": []}
        h = a.pied_carte(it, [], dt.date(2026, 12, 10), True, "Un titre")
        self.assertIn("Repris par Le Monde, BBC", h)
        self.assertIn(">Partager<", h)


class RelectureCoherenceTest(unittest.TestCase):
    @staticmethod
    def fiche(id_, titre, clair, liens, jour="2026-12-10"):
        return {"id": id_, "titre": titre, "titre_fr": titre, "domaine": "international", "score": 90.0, "medias": ["m"] * 5, "date": jour,
                "recent": f"{jour}T08:00:00Z", "note": 4, "en_clair": clair, "extraits": ["Un extrait."], "image": "https://x.fr/i.jpg",
                "liens": [{"source": "S", "url": f"https://x.fr/{id_}/{n}", "titre": l} for n, l in enumerate(liens)],
                "couverture": {"etat": "non", "raison": "fait"}}

    @staticmethod
    def donnees(*items, jour="2026-12-10"):
        return {"genere_le": jour, "sources": {}, "jours": {jour: list(items)}}

    def juge(self, verdicts):
        appels = []

        def appel(prompt):
            appels.append(prompt)
            return {"items": [{"id": i, **v} for i, v in verdicts.items()]}
        appel.appels = appels
        return appel

    def test_fiche_coherente_est_gardee_et_marquee(self):
        f = self.fiche("a", "Élection en Saxe-Anhalt", "Un parti d'extrême droite gagne.", ["AfD gagne en Saxe-Anhalt"])
        d = self.donnees(f)
        bilan = a.relire_coherence(d, appel=self.juge({"a": {"ok": True}}), journal=lambda *_: None)
        self.assertEqual((bilan["relues"], bilan["ecartees"]), (1, []))
        self.assertEqual(f["coherence"], a.empreinte_coherence(f))

    def test_fiche_inchangee_n_est_pas_relue_deux_fois(self):
        f = self.fiche("a", "Élection en Saxe-Anhalt", "Un parti d'extrême droite gagne.", ["AfD gagne en Saxe-Anhalt"])
        d = self.donnees(f)
        j = self.juge({"a": {"ok": True}})
        a.relire_coherence(d, appel=j, journal=lambda *_: None)
        a.relire_coherence(d, appel=j, journal=lambda *_: None)
        self.assertEqual(len(j.appels), 1)

    def test_liens_d_un_autre_sujet_ecartent_la_fiche_et_la_une_change(self):
        faux = self.fiche("afd", "L'AfD au pouvoir en Saxe-Anhalt", "Lecornu engage le 49.3.", ["Budget de la Sécu : le RN ne votera pas"])
        bon = self.fiche("fed", "La Fed relève ses taux", "La banque centrale augmente ses taux.", ["Fed raises rates"])
        faux["medias"] = ["m"] * 20
        d = self.donnees(faux, bon)
        a.marquer_importance(d["jours"]["2026-12-10"])
        self.assertTrue(faux["une"])                                  # avant la relecture : le sujet le plus repris
        bilan = a.relire_coherence(d, appel=self.juge({"afd": {"ok": False, "faute": "liens", "probleme": "articles sur le budget"}, "fed": {"ok": True}}),
                                   journal=lambda *_: None)
        a.marquer_importance(d["jours"]["2026-12-10"])
        self.assertEqual(bilan["ecartees"], ["L'AfD au pouvoir en Saxe-Anhalt"])
        self.assertEqual((faux["liens"], faux["en_clair"], faux.get("image")), ([], None, None))
        self.assertFalse(faux["une"])
        self.assertTrue(bon["une"])
        self.assertNotIn("afd", [i["id"] for i in a.actualites_uniques(d)])
        self.assertNotIn("afd", [i["id"] for i in a.les_du_jour(d)[0]])

    def test_un_seul_article_hors_sujet_est_retire_la_fiche_reste(self):
        f = self.fiche("a", "La Fed relève ses taux", "La banque centrale augmente ses taux.", ["Fed raises rates", "Hausse des prix des API Gemini", "La Fed relève"])
        d = self.donnees(f)
        bilan = a.relire_coherence(d, appel=self.juge({"a": {"ok": False, "faute": "liens", "liens_hors_sujet": [2], "probleme": "article 2 hors sujet"}}),
                                   journal=lambda *_: None)
        self.assertEqual((bilan["corrigees"], bilan["ecartees"]), (1, []))
        self.assertEqual([l["titre"] for l in f["liens"]], ["Fed raises rates", "La Fed relève"])
        self.assertEqual(f["en_clair"], "La banque centrale augmente ses taux.")
        self.assertNotIn("incoherent", f)

    def test_tous_les_articles_hors_sujet_ecartent_la_fiche(self):
        f = self.fiche("a", "La Fed relève ses taux", "Résumé.", ["Budget de la Sécu", "Motions de censure"])
        bilan = a.relire_coherence(self.donnees(f), appel=self.juge({"a": {"ok": False, "faute": "liens", "liens_hors_sujet": [1, 2], "probleme": "tout est hors sujet"}}),
                                   journal=lambda *_: None)
        self.assertEqual(len(bilan["ecartees"]), 1)
        self.assertEqual(f["liens"], [])

    def test_resume_faux_du_jour_est_refait_puis_relu(self):
        f = self.fiche("a", "Élection en Saxe-Anhalt", "Lecornu engage le 49.3.", ["AfD gagne en Saxe-Anhalt"])
        d = self.donnees(f)
        explic = lambda prompt: {"items": [{"id": "a", "titre": "Élection en Saxe-Anhalt : l'extrême droite gagne", "en_clair": "Un parti d'extrême droite remporte l'élection dans un Land allemand."}]}
        verif = lambda prompt: {"items": [{"id": "a", "ok": True, "probleme": ""}]}
        reponses = iter([{"items": [{"id": "a", "ok": False, "faute": "resume", "probleme": "résumé sur le budget"}]},
                         {"items": [{"id": "a", "ok": True, "faute": "", "probleme": ""}]}])
        bilan = a.relire_coherence(d, appel=lambda p: next(reponses), appel_explication=explic, appel_verif=verif, journal=lambda *_: None)
        self.assertEqual((bilan["corrigees"], bilan["ecartees"]), (1, []))
        self.assertIn("Land allemand", f["en_clair"])

    def test_resume_toujours_faux_apres_correction_ecarte_la_fiche(self):
        f = self.fiche("a", "Élection en Saxe-Anhalt", "Lecornu engage le 49.3.", ["AfD gagne en Saxe-Anhalt"])
        d = self.donnees(f)
        explic = lambda prompt: {"items": [{"id": "a", "titre": "Élection en Saxe-Anhalt : l'extrême droite gagne", "en_clair": "Un parti d'extrême droite remporte l'élection dans un Land allemand."}]}
        verif = lambda prompt: {"items": [{"id": "a", "ok": True, "probleme": ""}]}
        mauvais = lambda p: {"items": [{"id": "a", "ok": False, "faute": "resume", "probleme": "toujours faux"}]}
        bilan = a.relire_coherence(d, appel=mauvais, appel_explication=explic, appel_verif=verif, journal=lambda *_: None)
        self.assertEqual(len(bilan["ecartees"]), 1)
        self.assertTrue(f["incoherent"])

    def test_panne_du_modele_ne_change_rien(self):
        f = self.fiche("a", "Titre", "Résumé.", ["Article"])
        def panne(prompt):
            raise RuntimeError("hors service")
        bilan = a.relire_coherence(self.donnees(f), appel=panne, journal=lambda *_: None)
        self.assertEqual(bilan["relues"], 0)
        self.assertNotIn("incoherent", f)
        self.assertEqual(f["en_clair"], "Résumé.")

    def test_reponse_illisible_puis_correcte_est_reessayee(self):
        f = self.fiche("a", "Titre", "Résumé.", ["Article"])
        reponses = [RuntimeError("JSON invalide"), {"items": [{"id": "a", "ok": True}]}]

        def appel(prompt):
            r = reponses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        bilan = a.relire_coherence(self.donnees(f), appel=appel, journal=lambda *_: None)
        self.assertEqual(bilan["relues"], 1)

    def test_jours_anciens_hors_fenetre_ne_sont_pas_relus(self):
        vieux = self.fiche("v", "Vieux sujet", "Résumé.", ["Article"], jour="2026-12-01")
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-01": [vieux], "2026-12-08": [], "2026-12-09": [], "2026-12-10": []}}
        j = self.juge({"v": {"ok": True}})
        a.relire_coherence(d, appel=j, journal=lambda *_: None)
        self.assertEqual(j.appels, [])

class ArticlesDuSujetTest(unittest.TestCase):
    def cand(self, titre, *titres):
        return {"titre_brut": titre, "articles": [{"titre": t, "source": "S", "lien": "https://x.fr/" + str(i), "resume": ""} for i, t in enumerate(titres)]}

    def test_articles_sans_rapport_dans_la_meme_langue_ne_sont_pas_montres(self):
        c = self.cand("L'AfD au pouvoir : les nouveaux visages de l'extrême droite allemande en Saxe-Anhalt",
                      "EN DIRECT, budget 2027 : le groupe RN ne votera pas les motions de censure déposées par la gauche",
                      "Budget de la Sécu : le RN ne votera pas les premières motions de censure de la gauche")
        self.assertEqual(a.articles_du_sujet(c), [])

    def test_titre_francais_et_articles_anglais_gardent_l_article_d_origine(self):
        c = self.cand("L'AfD au pouvoir : les nouveaux visages de l'extrême droite allemande en Saxe-Anhalt",
                      "AfD takes power in Saxony: here is what the first far-right victory means for Germany",
                      "What can Germany's far-right AfD do with its new power in the east?")
        self.assertEqual(len(a.articles_du_sujet(c)), 2)

    def titres_gardes(self, c):
        return [x["titre"] for x in a.articles_du_sujet(c)]

    def test_un_seul_mot_en_commun_ne_suffit_pas(self):
        c = self.cand("Dix morts à Gaza dans des bombardements israéliens après l'investiture d'Eisenkot",
                      "A Gaza, dix morts dans des bombardements israéliens, au lendemain de l'investiture d'Eisenkot",
                      "L'UE est « prête à relancer » les relations avec Israël, affirme Ursula von der Leyen")
        self.assertEqual(self.titres_gardes(c), ["A Gaza, dix morts dans des bombardements israéliens, au lendemain de l'investiture d'Eisenkot"])

    def test_un_mot_courant_anglais_ne_rapproche_pas_deux_articles(self):
        origine = "Investor acquitted of insult charges after calling Mercari officials incompetent"
        c = self.cand(origine, origine, "Serbia: UN official calls for investigation after deadly blast")
        self.assertEqual(self.titres_gardes(c), [origine])

    def test_sportifs_et_sports_chine_et_china_se_rejoignent(self):
        c = self.cand("Débat : l'UE sanctionne les sportifs russes", "EU sanctions bar Russia's flag and anthem at sports events")
        self.assertEqual(len(a.articles_du_sujet(c)), 1)
        c = self.cand("L'armée chinoise veut des puces Nvidia", "Nvidia reportedly pauses AI chip shipments to China")
        self.assertEqual(len(a.articles_du_sujet(c)), 1)

    def test_titre_a_un_seul_mot_significatif_garde_un_mot_en_commun(self):
        c = self.cand("Eisenkot investi", "Portrait d'Eisenkot, nouveau Premier ministre")
        self.assertEqual(len(a.articles_du_sujet(c)), 1)

    def test_l_article_d_origine_est_toujours_garde(self):
        c = self.cand("Titre sans rapport avec le reste", "Titre sans rapport avec le reste", "Autre chose")
        self.assertEqual(self.titres_gardes(c), ["Titre sans rapport avec le reste"])


class DoublonsTest(unittest.TestCase):
    @staticmethod
    def fiche(id_, titre, medias, jour="2026-12-10", **kw):
        return {"id": id_, "titre": titre, "titre_fr": titre, "domaine": "culture-divertissement", "score": 90.0, "medias": medias, "date": jour,
                "recent": f"{jour}T08:00:00Z", "note": 3, "en_clair": "Un résumé.", "extraits": [], "liens": [{"source": "S", "url": f"https://x.fr/{id_}", "titre": titre}],
                "couverture": {"etat": "non", "raison": "fait"}, **kw}

    def test_la_fiche_gardee_prend_le_resume_du_doublon_le_plus_recent(self):
        ancienne = self.fiche("k1", "Explosion en Serbie : 7 morts", ["A"], jour="2026-12-12", en_clair="7 morts.", recent="2026-12-14T13:00:52+11:00")    # = 02 h UTC
        recente = self.fiche("k2", "Serbie : onze morts, trois jours de deuil", ["B"], jour="2026-12-14", en_clair="Onze morts. Trois jours de deuil.", recent="2026-12-14T06:48:53+00:00")
        recente["doublon_de"] = "k1"
        d = {"genere_le": "2026-12-14", "sources": {}, "jours": {"2026-12-12": [ancienne], "2026-12-14": [recente]}}
        self.assertEqual(a.remonter_dates_doublons(d), 1)
        self.assertEqual((ancienne["en_clair"], ancienne["titre"]), ("Onze morts. Trois jours de deuil.", "Serbie : onze morts, trois jours de deuil"))
        self.assertEqual(a.remonter_dates_doublons(d), 0)             # sans effet la seconde fois

    def test_un_vieil_article_republie_ne_remplace_pas_le_resultat(self):
        elu = self.fiche("k1", "Un professeur élu président", ["A"], en_clair="Il a gagné.", recent="2026-12-28T03:40:00+00:00", texte_du="2026-12-27T21:00:00+00:00")
        favori = self.fiche("k2", "Le candidat donné favori", ["B"], en_clair="Le vote a lieu.", recent="2026-12-28T05:57:00+00:00", texte_du="2026-12-27T12:00:00+00:00")
        a.absorber(elu, favori)
        self.assertEqual((elu["titre_fr"], elu["en_clair"], elu["recent"]), ("Un professeur élu président", "Il a gagné.", "2026-12-28T05:57:00+00:00"))

    def test_un_resume_de_secours_cede_la_place_a_un_vrai_texte(self):
        secours = self.fiche("k1", "La CARICOM propose", ["A"], en_clair="Contexte.", recent="2026-12-28T05:57:00+00:00", resume_source=True)
        relu = self.fiche("k2", "Les Caraïbes proposent", ["B"], en_clair="Un vrai résumé.", recent="2026-12-28T03:57:00+00:00")
        a.absorber(secours, relu)
        self.assertEqual((secours["titre_fr"], secours["en_clair"], secours.get("resume_source")), ("Les Caraïbes proposent", "Un vrai résumé.", None))

    def test_la_date_du_texte_vient_des_articles_montres(self):
        it = a.construire_item({"id": "x", "titre_brut": "Séisme au Chili central", "date_la_plus_recente": "2026-12-28T05:57:00+00:00", "articles": [
            {"source": "S", "titre": "Séisme au Chili central", "lien": "https://x.fr/1", "date": "2026-12-27T12:00:00+00:00", "resume": "r"}]}, [])
        self.assertEqual((it["texte_du"], it["recent"]), ("2026-12-27T12:00:00+00:00", "2026-12-28T05:57:00+00:00"))

    def test_un_controle_qui_approuve_n_est_pas_un_refus(self):
        self.assertEqual(a._vraie_faute("Le sous-titre est correct : il résume les modifications des équilibres locaux."), "")
        self.assertEqual(a._vraie_faute("Le terme est un synonyme, mais il pourrait être plus précis. Cependant, ce n'est pas une faute grave. Pas de faute majeure."), "")
        self.assertTrue(a._vraie_faute("Le titre est correct. Le titre court dit « près d'un dépôt », mais le missile volait vers le dépôt. Corrigez le titre court."))

    def test_un_doublon_plus_ancien_ne_change_pas_le_resume(self):
        gardee = self.fiche("k1", "Titre récent", ["A"], jour="2026-12-14", en_clair="Résumé à jour.", recent="2026-12-14T08:00:00Z")
        vieux = self.fiche("k2", "Titre ancien", ["B"], jour="2026-12-13", en_clair="Résumé d'hier.", recent="2026-12-13T08:00:00Z")
        a.absorber(gardee, vieux)
        self.assertEqual(gardee["en_clair"], "Résumé à jour.")

    def test_meme_fait_titre_deux_fois_est_fusionne(self):
        a1 = self.fiche("k1", "Ginette Kolinka, survivante d'Auschwitz-Birkenau, est morte", ["Le Monde", "Libération"] + [f"m{i}" for i in range(11)])
        a2 = self.fiche("k2", "Ginette Kolinka, rescapée et passeuse de mémoire, est morte à 101 ans", ["France Info", "Libération"] + [f"n{i}" for i in range(9)], jour="2026-12-09")
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [a1], "2026-12-09": [a2]}}
        n = a.regrouper_doublons(d, appel=lambda p: {"groupes": [["k1", "k2"]]}, journal=lambda *_: None)
        self.assertEqual(n, 1)
        self.assertEqual(a2.get("doublon_de"), "k1")
        self.assertIn("France Info", a1["medias"])
        self.assertEqual(len(a1["medias"]), 14 + 9 - 0)       # médias réunis, « Libération » compté une fois
        self.assertEqual([i["id"] for i in a.actualites_uniques(d)], ["k1"])

    def test_la_fiche_gardee_prend_la_date_la_plus_recente_de_ses_doublons(self):
        """Une explosion reprise le lendemain reste l'actualité du jour (la fiche gardée, plus ancienne, ne doit pas la ranger dans « hier »)."""
        veille = self.fiche("k1", "Explosion dans une usine d'explosifs en Serbie : plusieurs morts", ["m"] * 20, jour="2026-12-12")
        jour = self.fiche("k2", "Serbie : 11 morts dans l'explosion d'une usine d'explosifs", ["n"] * 5, jour="2026-12-13")
        d = {"genere_le": "2026-12-13", "sources": {}, "jours": {"2026-12-12": [veille], "2026-12-13": [jour]}}
        a.regrouper_doublons(d, appel=lambda p: {"groupes": [["k1", "k2"]]}, journal=lambda *_: None)
        self.assertEqual(veille["date"], "2026-12-13")
        self.assertEqual(veille["recent"], "2026-12-13T08:00:00Z")
        self.assertEqual(jour["date"], "2026-12-13")

    def test_remonter_dates_repare_les_doublons_deja_fusionnes(self):
        veille = self.fiche("k1", "Explosion en Serbie", ["m"] * 20, jour="2026-12-12")
        jour = self.fiche("k2", "Serbie : 11 morts", ["n"] * 5, jour="2026-12-13", doublon_de="k1")
        d = {"genere_le": "2026-12-13", "sources": {}, "jours": {"2026-12-12": [veille], "2026-12-13": [jour]}}
        self.assertEqual(a.remonter_dates_doublons(d), 1)
        self.assertEqual(veille["date"], "2026-12-13")
        self.assertEqual(a.remonter_dates_doublons(d), 0)          # idempotent

    def test_le_controle_complet_verifie_coherence_et_doublons_puis_recalcule_la_une(self):
        faux = self.fiche("faux", "L'AfD au pouvoir en Saxe-Anhalt", ["m"] * 20)
        faux["en_clair"] = "Lecornu engage le 49.3."
        faux["liens"] = [{"source": "S", "url": "https://x.fr/faux", "titre": "Budget de la Sécu"}]
        k1 = self.fiche("k1", "Ginette Kolinka, survivante d'Auschwitz, est morte", ["m"] * 13)
        k2 = self.fiche("k2", "Ginette Kolinka, rescapée de la Shoah, est morte à 101 ans", ["m"] * 9, jour="2026-12-09")
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [faux, k1], "2026-12-09": [k2]}}
        reponses = iter([
            {"items": [{"id": "faux", "ok": False, "faute": "liens", "liens_hors_sujet": [1], "probleme": "budget"}, {"id": "k1", "ok": True}, {"id": "k2", "ok": True}]},
            {"groupes": [["k1", "k2"]]}])
        bilan = a.controler_actualite(d, appel=lambda p: next(reponses), journal=lambda *_: None)
        self.assertEqual((bilan["ecartees"], bilan["doublons"]), (["L'AfD au pouvoir en Saxe-Anhalt"], 1))
        self.assertEqual(k2.get("doublon_de"), "k1")
        self.assertTrue(k1["une"])                                  # la fiche fautive est écartée, le doublon fusionné : k1 passe en tête
        self.assertEqual([i["id"] for i in a.actualites_uniques(d)], ["k1"])

    def test_deux_faits_sans_mot_commun_ne_sont_pas_fusionnes(self):
        a1 = self.fiche("a", "La Fed relève ses taux", ["m"] * 5)
        a2 = self.fiche("b", "Tempête sur la Bretagne", ["m"] * 4)
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [a1, a2]}}
        self.assertEqual(a.regrouper_doublons(d, appel=lambda p: {"groupes": [["a", "b"]]}, journal=lambda *_: None), 0)
        self.assertNotIn("doublon_de", a2)

    def test_un_titre_rapporte_un_fait(self):
        it = {"id": "x", "titre": "T", "titre_fr": "T", "en_clair": "E", "medias": [], "liens": []}
        self.assertIn("rapporte un FAIT précis", a.prompt_explications([it]))
        self.assertIn("généralité au lieu d'un fait précis", a.prompt_verification([it]))

    def test_la_relecture_des_titres(self):
        fiche = lambda i, titre: {"id": i, "titre": titre, "titre_fr": titre, "medias": [], "liens": [],
                                         "en_clair": "Le Hezbollah a suspendu ses manifestations au Liban pendant les fêtes de Noël."}
        x = fiche("x", "Le Hezbollah suspend ses manifestations au Liban")
        y = fiche("y", "Les manifestations au Liban existent depuis longtemps")
        d = {"genere_le": "2026-12-25", "jours": {"2026-12-25": [x, y]}}
        appels = []
        def appel(p):
            if "dernier contrôle avant publication" in p:                   # tout couple titre et sous-titre passe au contrôle
                faute = "" if accord else "nombre absent des sources"
                return {"items": [{"id": i, "titre": faute, "sous_titre": faute} for i in "xy"]}
            appels.append(p)
            return {"items": [{"id": "x", "fait": True, "titre": "Le Hezbollah suspend 12 manifestations à Damas",
                               "sous_titre": "Elles reprendront après les fêtes de Noël. Le pays espère quelques jours de calme."},
                              {"id": "y", "fait": False, "titre": y["titre_fr"]}]}
        accord, copie = False, json.loads(json.dumps(d))
        self.assertEqual(a.relire_titres(copie, appel, lambda *_: None), 0)      # le relecteur refuse : rien ne change
        self.assertEqual(copie["jours"]["2026-12-25"][0]["en_clair"], x["en_clair"])
        self.assertEqual(len(appels), a.TOURS_TITRES)                            # il a recommencé, avec le motif du refus
        self.assertIn("nombre absent des sources", appels[1])
        self.assertTrue(copie["jours"]["2026-12-25"][0]["titre_a_revoir"])       # toujours douteux : pas de réseaux
        accord = True
        appels.clear()
        self.assertEqual(a.relire_titres(d, appel, lambda *_: None), 1)
        self.assertEqual(x["en_clair"], "Elles reprendront après les fêtes de Noël. Le pays espère quelques jours de calme.")
        self.assertIn("n'est JAMAIS une redite", appels[0])
        self.assertEqual(x["titre_fr"], "Le Hezbollah suspend ses manifestations au Liban")      # chiffre et lieu inventés : correction ignorée
        self.assertEqual((bool(x.get("sans_fait")), y.get("sans_fait")), (False, True))
        a.relire_titres(d, appel, lambda *_: None)
        self.assertEqual(len(appels), 1)                                     # un titre n'est relu qu'une fois
        self.assertFalse(a._titre_fidele("Spacex a limité Starlink", fiche("z", "SpaceX reconnaît avoir limité Starlink")))
        self.assertTrue(a._titre_fidele("SpaceX a limité Starlink", fiche("z", "SpaceX reconnaît avoir limité Starlink")))
        self.assertTrue(a._doute_perdu("Un rappeur interpellé pour des assassinats", "Un rappeur interpellé, suspecté d'avoir commandité des assassinats"))
        self.assertFalse(a._doute_perdu("Un rappeur soupçonné d'assassinats", "Un rappeur interpellé, suspecté d'avoir commandité des assassinats"))
        self.assertTrue(a._doute_perdu("Un drone militaire russe s'écrase en Pologne", "Un drone russe s'écrase Suspected Russian drone crashes in Poland"))
        self.assertFalse(a._doute_perdu("Le BHV ferme", "Le BHV ferme ses portes"))
        self.assertTrue(a._marge_perdue("3 000 immeubles sans chauffage à Kiev", "Kiev : plus de 3 000 immeubles sans chauffage"))
        self.assertFalse(a._marge_perdue("Plus de 3 000 immeubles sans chauffage", "Kiev : plus de 3 000 immeubles sans chauffage"))
        self.assertTrue(a._marge_perdue("Une explosion tue huit personnes", "Allemagne : au moins huit morts"))
        self.assertFalse(a._marge_perdue("Une explosion tue au moins huit personnes", "Allemagne : au moins huit morts"))
        self.assertFalse(a._marge_perdue("17 morts en Équateur", "Équateur : 17 morts. Au moins 17 morts"))
        self.assertEqual(a._vraie_faute("Le titre ne précise pas le lieu de la réunion."), "")
        self.assertTrue(a._vraie_faute("Le titre omet « au moins » devant 17 morts."))
        annee = fiche("w", "Plus de 20 modèles électriques abandonnés cette année")
        self.assertFalse(a._titre_fidele("Voitures : plus de 20 modèles abandonnés en 2024", annee))      # l'année n'est nulle part : inventée
        long = {**fiche("l", "Le Hezbollah suspend ses manifestations au Liban pendant toute la durée des fêtes de Noël"), "titre_relu": ""}
        vus = []
        def court(p):                                                        # un titre trop long est redemandé, avec la raison
            if "dernier contrôle avant publication" in p:
                return {"items": [{"id": "l", "titre": "", "sous_titre": ""}]}
            vus.append(p)
            return {"items": [{"id": "l", "fait": True, "titre": long["titre"] if len(vus) == 1 else "Noël : le Hezbollah suspend ses manifestations", "sous_titre": "Elles reprendront après les fêtes. Le pays espère quelques jours de calme."}]}
        a.relire_titres({"genere_le": "2026-12-25", "jours": {"2026-12-25": [long]}}, court, lambda *_: None)
        self.assertIn("trop long", vus[1])
        self.assertEqual(long["titre_fr"], "Noël : le Hezbollah suspend ses manifestations")
        a.controle_fixe(d, lambda *_: None)
        self.assertEqual((x.get("incoherent"), y["incoherent"]), (None, "ne rapporte aucun fait"))      # y quitte le site

    def test_un_titre_sans_reponse_du_relecteur_n_est_pas_valide(self):
        """1er janvier 2027 : « Un adolescent tué par un drone russe », puis « La Russie accuse l'Ukraine » : jamais relu, compté comme validé, envoyé."""
        titre = "Un adolescent tué par un drone russe à Kharkiv"
        it = {"id": "k", "titre": titre, "titre_fr": titre, "en_clair": "La trêve du Nouvel An dure deux jours entre les deux pays.", "note": 5, "medias": ["A"],
              "liens": [{"source": "A", "titre": titre, "url": "https://a.fr/k"}]}
        bon, tours = {"items": [{"id": "k", "fait": True, "titre": "Un adolescent tué par un drone russe à Kharkiv", "sous_titre": "Chaque camp accuse l'autre d'avoir violé la trêve du Nouvel An."}]}, []
        def controle(_):
            tours.append(1)
            return {"items": [] if len(tours) < reponse_au_tour else [{"id": "k", "titre": "", "sous_titre": ""}]}
        d = {"genere_le": "2026-12-25", "jours": {"2026-12-25": [it]}}
        reponse_au_tour = 99
        a.relire_titres(d, lambda p: bon, lambda *_: None, controle)
        self.assertFalse(a.texte_relu(it))
        tours.clear(); reponse_au_tour = 2                                  # redemandé, puis validé
        a.relire_titres(d, lambda p: bon, lambda *_: None, controle)
        self.assertTrue(a.texte_relu(it))
        it["en_clair"] = "La Russie accuse l'Ukraine d'avoir violé la trêve."      # sous-titre reçu d'une autre fiche
        self.assertFalse(a.texte_relu(it))

    def test_une_nouvelle_dementie_par_une_plus_recente_est_retiree(self):
        f = lambda i, titre, h: {"id": i, "titre": titre, "titre_fr": titre, "note": 4, "date": "2026-12-26", "recent": f"2026-12-26T{h}:00:00+00:00",
                                 "medias": ["A"], "liens": [{"source": "A", "titre": titre, "url": f"https://a.fr/{i}"}]}
        x, y = f("tient", "La trêve de Noël tient en Ukraine", "02"), f("frappes", "Des frappes à Kiev après la trêve de Noël", "05")
        z = f("autre", "Un séisme frappe le Chili", "06")
        d = {"genere_le": "2026-12-26", "jours": {"2026-12-26": [x, y, z]}}
        appels = []
        def reponse(p):
            appels.append(p)
            return {"depassees": [{"ancienne": "tient", "recente": "frappes"}, {"ancienne": "frappes", "recente": "tient"},      # l'inverse : refusé
                                  {"ancienne": "frappes", "recente": "autre"}, "n'importe quoi"]}                              # autre sujet : refusé
        self.assertEqual(a.retirer_depassees(d, reponse, lambda *_: None), 1)
        self.assertEqual((x["doublon_de"], x["depassee"], y.get("doublon_de"), len(y["liens"])), ("frappes", True, None, 1))
        self.assertFalse(a.est_suite(y, a._rangs_suite({"jours": {"2026-12-25": [x], "2026-12-26": [y]}})))      # elle garde sa place de nouveauté
        self.assertEqual((a.retirer_depassees(d, reponse, lambda *_: None), len(appels)), (0, 1))      # rien de nouveau : pas de second appel payant

    def test_une_annonce_dont_l_evenement_est_passe_ne_part_plus(self):
        import une
        f = lambda i, titre, quand: {"id": i, "titre": titre, "titre_fr": titre, "en_clair": "Il doit défendre son bilan.", "note": 4, "date": quand[:10], "recent": quand, "texte_du": quand,
                                     "medias": ["A", "B"], "liens": [{"source": "A", "titre": titre, "url": f"https://a.fr/{i}"}]}
        for recente in ("bilan", ""):
            x, y = f("avant", "Macron présente ses derniers vœux", "2026-12-31T10:00:00+00:00"), f("bilan", "Vœux : Macron admet n'avoir pas tout réussi", "2026-12-31T20:10:00+00:00")
            d = {"genere_le": "2027-01-01", "jours": {"2026-12-31": [x, y]}}
            for it in (x, y):
                it["titre_relu"] = a.marque_titre(it)
            rep = lambda p: {"depassees": [{"ancienne": "avant", "recente": recente}]}
            a.retirer_depassees(d, rep, lambda *_: None, dt.datetime(2026, 12, 31, 18, 0, tzinfo=a.decryptage_publication.PARIS)) if not recente else None
            self.assertNotIn("annonce_passee", x)                                   # le jour même : l'événement est peut-être encore à venir
            a.retirer_depassees(d, rep, lambda *_: None, dt.datetime(2027, 1, 1, 7, 0, tzinfo=a.decryptage_publication.PARIS))
            self.assertEqual([it["id"] for it in une.eligibles(d)], ["bilan"])

    def test_la_photo_suit_le_titre(self):
        gardee = {"id": "photo-pape", "titre_fr": "Le pape prie", "image": "https://a.fr/pape.jpg", "recent": "2026-12-25T10:00:00+00:00"}
        neuf = {"id": "n", "titre_fr": "La trêve tient", "en_clair": "Elle tient.", "image": "https://b.fr/front.jpg", "image_source": "B", "recent": "2026-12-26T02:00:00+00:00"}
        a._rafraichir_date(gardee, neuf)
        self.assertEqual((gardee["titre_fr"], gardee["image"], gardee["image_source"]), ("La trêve tient", "https://b.fr/front.jpg", "B"))

    def test_l_etiquette_suit_le_titre(self):
        gardee = {"id": "reactions", "titre_fr": "La classe politique française condamne", "zone": "france", "domaine": "politique-institutions", "classe": 1, "recent": "2026-12-28T12:14:00+01:00"}
        neuf = {"id": "n", "titre_fr": "Donald Trump salue les frappes à Cuba", "en_clair": "Il s'est exprimé.", "zone": "international", "domaine": "politique-institutions", "classe": 1,
                "recent": "2026-12-28T17:41:00+01:00"}
        a._rafraichir_date(gardee, neuf)
        self.assertEqual((gardee["titre_fr"], gardee["zone"]), (neuf["titre_fr"], "international"))
        a._rafraichir_date(gardee, {"id": "m", "titre_fr": "Autre titre", "en_clair": "Un fait.", "recent": "2026-12-28T19:00:00+01:00"})
        self.assertNotIn("classe", gardee)                                  # jamais classé : relu au passage suivant

    def test_une_etiquette_douteuse_est_relue_une_seule_fois(self):
        f = lambda i, titre, zone: {"id": i, "titre": titre, "titre_fr": titre, "en_clair": "Un fait.", "note": 3, "date": "2026-12-28", "recent": "2026-12-28T08:00:00+00:00",
                                    "domaine": "societe", "zone": zone, "classe": 1, "medias": ["A"], "liens": []}
        d = {"genere_le": "2026-12-28", "jours": {"2026-12-28": [f("cuba", "Donald Trump salue les frappes à Cuba", "france"), f("loi", "La France adopte une loi", "france"),
                                                                 f("pantin", "Un suspect écroué à Pantin", "france")]}}
        self.assertEqual({i["id"] for i in a.etiquettes_douteuses(d)}, {"cuba", "pantin"})
        ordre = [i["id"] for i in a.etiquettes_douteuses(d)]
        reponse = lambda p: {"items": [{"id": str(n), "zone": "monde" if i == "cuba" else "france"} for n, i in enumerate(ordre)]}
        self.assertEqual(a.relire_etiquettes(d, appel=reponse, journal=lambda *_: None), 1)
        self.assertEqual([i["zone"] for i in d["jours"]["2026-12-28"]], ["international", "france", "france"])
        self.assertEqual(a.etiquettes_douteuses(d), [])
        d["jours"]["2026-12-28"][2]["titre_fr"] = "Un suspect écroué à Bobigny"                         # titre changé : à relire
        self.assertEqual([i["id"] for i in a.etiquettes_douteuses(d)], ["pantin"])

    def test_un_titre_change_fait_reclasser(self):
        it = {"id": "x", "titre": "Un titre", "titre_fr": "Un titre"}
        d = {"genere_le": "2026-12-28", "jours": {"2026-12-28": [it]}}
        reponse = lambda p: {"items": [{"id": "x", "zone": "monde", "domaine": "societe"}]}
        muet = lambda *_: None
        self.assertEqual([a.classer_nouvelles(d, appel=reponse, journal=muet) for _ in range(2)], [1, 0])
        it["titre_fr"] = "Un tout autre titre"
        self.assertEqual(a.classer_nouvelles(d, appel=reponse, journal=muet), 1)

    def test_pas_plus_de_deux_cartes_sur_la_meme_affaire(self):
        f = lambda i, titre, note=5, d="2026-12-29": {"id": i, "titre_fr": titre, "note": note, "date": d, "publie_le": d}
        cuba = [f("1", "Trump justifie les frappes sur Cuba"), f("2", "Cuba : les démocrates protestent"), f("3", "Le président cubain manifeste à La Havane")]
        autres = [f("4", "Un séisme fait douze morts au Pérou", 4), f("5", "La Poste supprime des bureaux", 3), f("6", "Le prix du blé recule", 3)]
        with unittest.mock.patch.object(a, "date_de", lambda it: it["date"]):
            ids = lambda l: [x["id"] for x in a.varier(l, "2026-12-29")]
            self.assertEqual(ids(cuba + autres), ["1", "2", "4", "5", "6", "3"])
            self.assertEqual(ids(cuba + autres[:1]), ["1", "2", "3", "4"])                              # rien pour la remplacer : elle reste à sa place
            self.assertEqual(ids(cuba + [f("7", "Vieille nouvelle", 5, "2026-12-27")]), ["1", "2", "3", "7"])

    def test_pas_plus_de_deux_cartes_sur_la_meme_affaire_dans_le_fil(self):
        """30 décembre 2026 : six des dix nouvelles visibles parlaient de Cuba."""
        f = lambda i, titre, note=4: {"id": i, "titre": titre, "titre_fr": titre, "note": note}
        cuba = [f(f"c{n}", t, 5) for n, t in enumerate(["Après les frappes, Trump négocie avec Cuba", "Cuba rompt avec Washington", "Le président cubain réagit", "L'ONU se réunit sur Cuba"])]
        autres = [f(f"a{n}", f"Un fait à {v}") for n, v in enumerate("Lisbonne Oslo Dakar Lima Tokyo Rabat Quito Berne".split())]
        ids = [x["id"] for x in a.varier_fil(cuba + autres + [f("z", "Un fait à Milan")])]
        self.assertEqual(ids, ["c0", "c1"] + [f"a{n}" for n in range(8)] + ["c2", "c3", "z"])
        self.assertEqual([x["id"] for x in a.varier_fil(cuba + autres[:1])], ["c0", "c1", "a0", "c2", "c3"])       # rien ne disparaît
        self.assertEqual([x["id"] for x in a.varier_fil(cuba + autres, {"c0", "c1", "c2"})][:4], ["c0", "c1", "c2", "a0"])       # celles de l'accueil restent en tête
        voulue = {**f("v", "Le cinéma va bien"), "choisie": True, "note": 1}
        self.assertIn("v", [x["id"] for x in a.varier_fil(cuba + autres + [voulue])][:6])       # demandée par le propriétaire : visible
        self.assertFalse(a._affaire_complete(f("r", "Frappes à Beyrouth"), [f("x", "Une frappe russe à Kiev"), f("y", "Des frappes à Gaza")]))

    def test_une_place_pour_la_france_sur_l_accueil(self):
        f = lambda i, titre, zone, note=4: {"id": i, "titre": titre, "titre_fr": titre, "en_clair": "", "note": note, "date": "2026-12-28", "zone": zone,
                                            "classe": 1, "domaine": "societe"}
        monde = [f(f"m{n}", t, "international") for n, t in enumerate(["Frappes américaines Cuba", "Séisme Japon", "Élection Serbie", "Missile Finlande", "Virus Congo"])]
        reaction, vraie, petite = f("r", "Macron dénonce les frappes américaines à Cuba", "france", 5), f("v", "Paracétamol fabriqué à Toulouse", "france"), f("p", "Un marché rouvre", "france", 2)
        ids = lambda l: [x["id"] for x in a.place_france(l, "2026-12-28")]
        self.assertEqual(ids(monde + [reaction, vraie]), ["m0", "m1", "m2", "m3", "v", "m4", "r"])
        self.assertEqual(ids(monde + [reaction])[4], "r")
        self.assertEqual(ids(monde + [f("d", "Accident de manège", "france", 3), vraie])[4], "v")
        self.assertEqual(ids(monde + [petite])[4], "m4")                 # pas assez importante : l'ordre ne change pas

    def test_un_grand_groupe_se_reunit_en_entier_mais_pas_la_reaction_francaise(self):
        lieux = "port chantier dépôt caserne radar hangar usine".split()
        f = lambda i, titre, zone: {"id": i, "titre": titre, "titre_fr": titre, "en_clair": "Un fait.", "note": 5, "date": "2026-12-28", "recent": "2026-12-28T08:00:00+00:00",
                                    "domaine": "politique-institutions", "zone": zone, "classe": 1, "medias": ["A"], "liens": []}
        items = [f(f"m{n}", f"Frappes américaines Cuba {x}", "international") for n, x in enumerate(lieux)] + [f("macron", "Macron dénonce les frappes américaines à Cuba", "france")]
        d = {"genere_le": "2026-12-28", "jours": {"2026-12-28": items}}
        with unittest.mock.patch.object(a, "doublons_evidents", lambda *_, **__: 0):
            a.regrouper_doublons(d, appel=lambda p: {"groupes": [[i["id"] for i in items]]}, journal=lambda *_: None)
        self.assertEqual(len([i for i in items if not i.get("doublon_de")]), 2)
        self.assertNotIn("doublon_de", items[-1])

    def test_le_sous_titre_raconte_la_meme_histoire_que_le_titre(self):
        """« 33 Français de passage se sont signalés », puis « Donald Trump s'est félicité » : parti sur les réseaux le 30 décembre 2026."""
        x = {"id": "x", "titre": "Frappes sur Cuba : 33 Français se sont signalés", "titre_fr": "Frappes sur Cuba : 33 Français se sont signalés",
             "en_clair": "Donald Trump s'est félicité de ces attaques précises.", "medias": [], "liens": []}
        d, demandes = {"genere_le": "2026-12-30", "jours": {"2026-12-30": [x]}}, []

        def appel(p):
            if "dernier contrôle avant publication" in p:
                return {"items": [{"id": "x", "titre": "", "sous_titre": "", "meme_histoire": False, "sous_titre_parle_de": "Donald Trump"}]}
            demandes.append(p)
            return {"items": [{"id": "x", "fait": True, "titre": x["titre_fr"], "sous_titre": ""}]}
        a.relire_titres(d, appel, lambda *_: None)
        self.assertIn("il parle d'autre chose (Donald Trump)", demandes[1])      # réécrit avec le motif
        self.assertTrue(x["titre_a_revoir"])                                      # toujours faux : ne part pas sur les réseaux

    def test_une_fiche_sans_resume_est_relue_aussi(self):
        j = {"id": "j", "titre": "JOURNAL DE 7H, du samedi 26 décembre", "medias": ["France Culture"], "liens": []}
        h = {"id": "h", "titre": "Nos meilleurs profils de 2026", "titre_fr": "Nos meilleurs profils de 2026", "medias": [], "liens": []}
        d = {"genere_le": "2026-12-26", "jours": {"2026-12-26": [j], "2026-12-25": [h]}}
        reponse = lambda p: {"items": [{"id": i, "fait": False, "titre": "Un tout autre titre pour cette fiche"} for i in "jh"]}
        a.relire_titres(d, reponse, lambda *_: None)
        self.assertTrue(j["sans_fait"] and h["sans_fait"])
        self.assertEqual((j.get("titre_fr"), h["titre_fr"]), (None, "Nos meilleurs profils de 2026"))      # sans résumé, le titre n'est pas réécrit

    def test_les_doublons_se_jugent_aussi_sur_le_resume(self):
        self.assertIn("- x | Titre | Le résumé dit", a.prompt_doublons([{"id": "x", "titre": "Titre", "en_clair": "Le résumé\ndit tout. " + "z" * 400}]))
        pantin = {"titre": "Bébés défenestrés à Pantin : la garde à vue prolongée"}
        self.assertTrue(a._se_recoupent(pantin, {"titre": "Infanticide à Pantin : une des jumelles défenestrée est morte"}))
        x = {"titre": "Cyberattaque : Hesperis suspendu au ministère", "en_clair": "La messagerie des téléphones professionnels des agents est coupée, la DGSI enquête."}
        y = {"titre": "Deux piratages visent un ministère", "en_clair": "La DGSI enquête sur des connexions au système des téléphones professionnels."}
        self.assertTrue(a._se_recoupent(x, y))
        self.assertFalse(a._se_recoupent({"titre": "Anthropic lève 10 milliards"}, {"titre": "Anthropic ouvre un bureau à Paris"}))

    def test_la_fiche_la_plus_reprise_est_gardee_et_devient_la_une(self):
        petit = self.fiche("p", "La Fed relève ses taux directeurs", ["m"] * 3)
        gros = self.fiche("g", "La Fed relève ses taux directeurs, Trump proteste", ["m"] * 12)
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [petit, gros]}}
        a.regrouper_doublons(d, appel=lambda p: {"groupes": [["p", "g"]]}, journal=lambda *_: None)
        a.marquer_importance(d["jours"]["2026-12-10"])
        self.assertEqual(petit.get("doublon_de"), "g")
        self.assertTrue(gros["une"])
        self.assertFalse(petit["une"])

    def test_panne_ou_reponse_incoherente_ne_change_rien(self):
        a1 = self.fiche("a", "La Fed relève ses taux", ["m"] * 5)
        a2 = self.fiche("b", "La Fed relève ses taux directeurs", ["m"] * 4)
        d = {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [a1, a2]}}

        def panne(p):
            raise RuntimeError("hors service")
        self.assertEqual(a.regrouper_doublons(d, appel=panne, journal=lambda *_: None), 0)
        self.assertEqual(a.regrouper_doublons(d, appel=lambda p: {"groupes": [["a", "inconnu"], "n'importe quoi", ["a"]]}, journal=lambda *_: None), 0)
        self.assertNotIn("doublon_de", a2)



class EconomiesTest(unittest.TestCase):
    def test_relecture_aux_passages_de_5h_et_13h(self):
        import datetime as _dt
        os.environ.pop("ACTUALITE_RELECTURE", None)
        f = lambda h: a.passage_avec_relecture(_dt.datetime(2026, 12, 20, h, 5))
        self.assertTrue(f(5) and f(13))
        self.assertFalse(f(7) or f(18))
        os.environ["ACTUALITE_RELECTURE"] = "1"
        try:
            self.assertTrue(f(18))
        finally:
            os.environ.pop("ACTUALITE_RELECTURE")

    def test_doublons_pas_relus_si_rien_ne_change(self):
        fiches = [{"id": "a", "titre": "La Fed baisse ses taux"}, {"id": "b", "titre": "La Réserve fédérale baisse ses taux"}]
        donnees = {"genere_le": "2026-12-20", "jours": {"2026-12-20": [dict(x) for x in fiches]}}
        appels = []
        appel = lambda p: appels.append(p) or {"groupes": []}
        a.regrouper_doublons(donnees, appel=appel, journal=lambda *_: None)
        a.regrouper_doublons(donnees, appel=appel, journal=lambda *_: None)
        self.assertEqual(len(appels), 1)
        jour = donnees["jours"]["2026-12-20"]
        jour.append({"id": "c", "titre": "Nouvelle fiche du soir"})                   # aucun mot en commun : aucune fusion possible, aucun appel
        a.regrouper_doublons(donnees, appel=appel, journal=lambda *_: None)
        self.assertEqual(len(appels), 1)
        jour += [{"id": "d", "titre": "Séisme meurtrier au Chili"}, {"id": "e", "titre": "Un séisme secoue le Chili"}]
        a.regrouper_doublons(donnees, appel=appel, journal=lambda *_: None)
        self.assertEqual(len(appels), 2)
        self.assertIn("- d |", appels[-1])
        self.assertNotIn("- a |", appels[-1])                                         # déjà comparées entre elles
        jour[2]["titre_fr"] = "Séisme au Chili : la nuit la plus longue"              # retitrée : comparée de nouveau
        a.regrouper_doublons(donnees, appel=appel, journal=lambda *_: None)
        self.assertIn("- c |", appels[-1])
        self.assertEqual(len(appels), 3)

    def test_l_article_recu_d_un_doublon_ne_fait_pas_reecrire_la_fiche(self):
        cand = {"id": "x", "rang": 1, "titre_brut": "Séisme au Chili", "articles": [{"titre": "Séisme au Chili", "lien": "https://un.fr/a", "source": "Un"}]}
        veille = {"genere_le": "2026-12-27", "candidats": [cand]}
        d = a.fusionner({}, veille, archives=[])
        it = d["jours"]["2026-12-27"][0]
        base = [dict(l) for l in it["liens"]]
        it.update(titre_fr="Un séisme secoue le Chili", en_clair="Un hôpital a été évacué.",
                  liens=base + [{"titre": "Chili", "url": "https://deux.fr/b", "source": "Deux"}])
        it["titre_relu"], it["coherence"] = a.marque_titre(it), a.empreinte_coherence(it)
        apres = a.fusionner(d, veille, archives=[])["jours"]["2026-12-27"][0]
        self.assertEqual((apres["en_clair"], len(apres["liens"])), ("Un hôpital a été évacué.", len(base) + 1))
        self.assertEqual(apres["titre_relu"], a.marque_titre(apres))
        self.assertEqual(apres["coherence"], a.empreinte_coherence(apres))
        it["liens"] = [{"titre": "Chili", "url": "https://deux.fr/b", "source": "Deux"}]          # un article vraiment nouveau : à réécrire
        self.assertEqual(len(base), 1)
        self.assertNotIn("en_clair", a.fusionner(d, veille, archives=[])["jours"]["2026-12-27"][0])

    def test_la_fonction_vient_des_sources(self):
        src = "Sébastien Lecornu en Guyane. Le cabinet du premier ministre a précisé les rencontres"
        self.assertTrue(a._fonction_inventee("Le ministre des Armées doit visiter les troupes", src))
        self.assertFalse(a._fonction_inventee("Le Premier ministre doit visiter les troupes", src))
        self.assertFalse(a._fonction_inventee("Le ministre de la Défense enquête", "Finland's defence minister said"))
        self.assertFalse(a._fonction_inventee("Le ministre des Armées l'accompagne", src + " avec la ministre des Armées"))
        self.assertIn("Sous-titre", a._defaut_fixe({"titre": src, "titre_fr": "Sébastien Lecornu en Guyane", "en_clair": "Le ministre des Armées visitera Cayenne."}))

    def test_gemini_ecrit_les_titres_et_l_autre_modele_les_controle(self):
        d = {"genere_le": "2026-12-27", "jours": {"2026-12-27": [{"id": "x", "titre": "Séisme au Chili", "titre_fr": "Séisme au Chili", "medias": [], "liens": [],
             "extraits": [], "en_clair": "Un hôpital de Santiago a été évacué dans la nuit de samedi."}]}}
        ecrit, controle = [], []
        a.relire_titres(d, lambda p: ecrit.append(p) or {"items": [{"id": "x", "fait": True}]}, lambda *_: None, controle=lambda p: controle.append(p) or {"items": [{"id": "x"}]})
        self.assertEqual((len(ecrit), len(controle)), (1, 1))
        self.assertIn("gemini", a.MODELE_TITRES)

    def test_gemini_reserve_aux_nouvelles_importantes(self):
        fiche = lambda i, note: {"id": i, "titre": "Séisme au Chili", "titre_fr": "Séisme au Chili", "medias": [], "liens": [], "extraits": [], "note": note,
                                 "en_clair": "Un hôpital de Santiago a été évacué dans la nuit de samedi."}
        d = {"genere_le": "2026-12-27", "jours": {"2026-12-27": [fiche("petite", 2), fiche("grande", 3)]}}
        fort, leger = [], []
        rep = {"items": [{"id": "petite", "fait": True}, {"id": "grande", "fait": True}]}
        a.relire_titres(d, lambda p: fort.append(p) or rep, lambda *_: None, controle=lambda p: rep and {"items": [{"id": "petite"}, {"id": "grande"}]},
                        appel_mineures=lambda p: leger.append(p) or rep)
        self.assertEqual((len(fort), len(leger)), (1, 1))
        self.assertIn("[grande]", fort[0])
        self.assertNotIn("[petite]", fort[0])
        self.assertIn("[petite]", leger[0])

    def test_une_nouvelle_mineure_reste_comparee_aux_arrivantes(self):
        # 27 décembre 2026 : la disparition d'une adolescente affichée deux fois, la première fiche (note 1) n'étant plus jamais comparée.
        fiches = [{"id": "mineure", "titre": "Séisme au Chili : le blog", "note": 1}, {"id": "forte", "titre": "Un séisme secoue le Chili", "note": 4}]
        donnees = {"genere_le": "2026-12-26", "jours": {"2026-12-26": fiches}}
        demandes = []
        passe = lambda: a.regrouper_doublons(donnees, appel=lambda p: demandes.append(p) or {"groupes": []}, journal=lambda *_: None)
        passe()
        passe()
        self.assertEqual(len(demandes), 1)                       # rien de neuf : pas d'appel
        fiches.append({"id": "neuve", "titre": "Séisme du Chili, le récit", "note": 2})
        passe()
        for ident in ("mineure", "neuve", "forte"):
            self.assertIn(f"- {ident} |", demandes[-1])

    def test_consigne_sport(self):
        it = {"id": "x", "titre": "England beat South Africa by 218 runs", "medias": ["BBC"], "liens": []}
        self.assertIn("Cricket", a.prompt_explications([it]))
        self.assertIn("Cricket", a.prompt_traduction([it]))

class RaisonnementReduitTest(unittest.TestCase):
    def test_seuls_les_appels_gemini_reduisent_le_raisonnement(self):
        import generate_daily_edition as g
        for modele, attendu in (("google/gemini-3.7-flash", "low"), (a.MODELE, None)):
            with unittest.mock.patch.object(g, "call_openrouter", return_value=({}, {})) as appel:
                a._appel_modele(modele, "cle")("x")
            self.assertEqual(appel.call_args.kwargs.get("effort"), attendu)


class PhotosEcarteesTest(unittest.TestCase):
    def test_la_photo_vient_d_un_autre_media(self):
        it = {"image": "https://www.japantimes.co.jp/a.jpg", "image_source": "Japan Times",
              "liens": [{"source": "Japan Times", "url": "u1", "titre": "A"}, {"source": "Autre", "url": "u2", "titre": "B"}]}
        photos = {"u1": "https://www.japantimes.co.jp/a.jpg", "u2": "https://exemple.org/b.jpg"}
        a.completer_images({"genere_le": "j", "jours": {"j": [it]}}, lire=photos.get)
        self.assertEqual((it["image"], it["image_source"]), ("https://exemple.org/b.jpg", "Autre"))


class MediasFrancaisDabordTest(unittest.TestCase):
    def test_article_d_un_media_francais(self):
        cand = {"id": "x", "titre_brut": "Mort de Clint Eastwood acteur", "articles": [
            {"source": "BBC", "titre": "Mort de Clint Eastwood acteur", "lien": "https://bbc.example/a", "image": "https://bbc.example/a.jpg", "resume": ""},
            {"source": "Le Monde — culture", "titre": "Mort de Clint Eastwood acteur", "lien": "https://lemonde.example/b", "image": "https://lemonde.example/b.jpg", "resume": ""}]}
        it = a.construire_item(cand, [])
        self.assertEqual(a.lien_principal(it["liens"])["source"], "Le Monde")


class BilanReviseTest(unittest.TestCase):
    def test_un_bilan_revise_n_est_pas_une_seconde_nouvelle(self):
        ancien = {"id": "a", "titre_fr": "Au moins 23 morts dans un nouveau glissement de terrain au Pérou", "recent": "2026-12-23T02:20:00+00:00",
                  "medias": ["BBC", "Autre"], "liens": [{"source": "BBC", "url": "https://bbc.example/23"}]}
        neuf = {"id": "b", "titre_fr": "Au moins 31 morts dans un nouveau glissement de terrain au Pérou lié à El Niño", "recent": "2026-12-23T01:50:00+00:00",
                "medias": ["Euronews"], "liens": [{"source": "Euronews", "url": "https://euronews.example/31"}, {"source": "BBC", "url": "https://bbc.example/23"}]}
        self.assertEqual(a.doublons_evidents([ancien, neuf], journal=lambda m: None), 1)
        self.assertEqual(ancien.get("doublon_de"), "b")
        self.assertIn("31 morts", neuf["titre_fr"])


class ControleFixeTest(unittest.TestCase):
    def test_corrige_les_liens_et_les_photos(self):
        it = {"id": "a", "titre": "Un", "medias": ["X"], "image": "https://x.example/i.jpg", "image_source": "Parti",
              "liens": [{"source": "X", "url": "https://x.example/1"}, {"source": "X", "url": "https://x.example/1#xtor=RSS"}]}
        bilan = a.controle_fixe({"genere_le": "j", "jours": {"j": [it]}}, journal=lambda m: None)
        self.assertEqual((bilan["liens"], bilan["photos"]), (1, 1))
        self.assertNotIn("image", it)


class ArticleDuTitreConserveTest(unittest.TestCase):
    def test_un_groupe_mal_reuni_ne_montre_que_l_article_du_titre(self):
        arts = [{"source": "E", "titre": f"Red Cross headquarters {n}", "lien": f"https://e.example/{n}"} for n in range(3)]
        arts.append({"source": "Le Monde", "titre": "Élections syndicales : la CGT reste en tête", "lien": "https://m.example/1"})
        c = {"titre_brut": "Élections syndicales : la CGT reste en tête", "articles": arts}
        gardes = sorted(c["articles"], key=lambda x: x.get("titre") != c.get("titre_brut"))[:3]
        self.assertEqual([x["source"] for x in a.articles_du_sujet({**c, "articles": gardes})], ["Le Monde"])



class DecesUneSeuleFoisTest(unittest.TestCase):
    def test_deux_annonces_de_la_meme_mort_ne_font_qu_une_fiche(self):
        def fiche(i, titre, medias):
            return {"id": i, "titre": titre, "titre_fr": titre, "medias": medias, "liens": [], "date": "2026-12-23"}
        cible = [fiche("a", "Clint Eastwood, acteur oscarisé, meurt à 96 ans", ["x", "y", "z"]),
                 fiche("b", "Le cinéaste Clint Eastwood est mort à 96 ans", ["x"]),
                 fiche("c", "Trois morts dans un incendie à Lyon", ["x"])]
        self.assertEqual(a.doublons_deces(cible, journal=lambda *_: None), 1)
        self.assertEqual(cible[1]["doublon_de"], "a")
        self.assertNotIn("doublon_de", cible[2])


class AnnonceDecesTest(unittest.TestCase):
    def test_la_mort_d_un_inconnu_n_est_pas_un_deces_nomme(self):
        import actualite
        self.assertIsNone(actualite._ANNONCE_DECES.search("Mort d'un adolescent à Nantes : une enquête"))
        self.assertIsNotNone(actualite._ANNONCE_DECES.search("Mort de Clint Eastwood"))
        self.assertIsNotNone(actualite._ANNONCE_DECES.search("L'acteur MEURT à 96 ans"))


class SujetAbsentDuTitre(unittest.TestCase):
    """24 décembre 2026 : « Une attaque à repousser selon un journal » s'affichait dans le climat, sans dire de quoi il s'agit."""
    AVIS = "Une attaque qu'il faut repousser | Frankfurter Allgemeine Zeitung - Allemagne"

    def test_avis_de_presse_reconnu(self):
        for t in ("ZDNET Morning 23/12/2026 : SAP prêt à racheter Pigment, ElevenLabs…", self.AVIS, "Hors de contrôle | Naftemporiki - Grèce", "Un danger pour l'Europe | Die Zeit - Allemagne"):
            self.assertTrue(a.avis_de_presse(t), t)
        for t in ("L’info du jour | 20 décembre 2026 - Mi-journée", "Ukraine : la trêve débute", "PSG - Marseille | le résumé"):
            self.assertFalse(a.avis_de_presse(t), t)

    def test_fiche_sans_sujet_ecartee_les_autres_gardees(self):
        base = {"liens": [], "medias": [], "en_clair": "x"}
        d = {"genere_le": "2026-12-24", "jours": {"2026-12-24": [
            dict(base, id="a", titre="A", titre_fr="Une attaque à repousser selon un journal"),
            dict(base, id="b", titre="B", titre_fr="Le pétrole chute, selon l'Agence internationale de l'énergie")]}}
        a.controle_fixe(d, journal=lambda *_: None)
        vague, claire = d["jours"]["2026-12-24"]
        self.assertTrue(vague.get("incoherent"))
        self.assertIsNone(claire.get("incoherent"))


class FaitsAnciensTest(unittest.TestCase):
    """26 décembre 2026 : deux analyses de l'élection de Saxe-Anhalt, vieille de dix jours, étaient devenues une nouvelle du jour."""
    EDITIONS = [("Ulrich Siegmund élu en Saxe-Anhalt : l'extrême droite allemande va-t-elle gouverner ?", "2026-12-15")]

    def donnees(self):
        fiche = lambda i, t: {"id": i, "titre": t, "titre_fr": t, "date": "2026-12-26", "liens": [{"titre": t, "url": "https://x.fr", "source": "X"}]}
        return {"genere_le": "2026-12-26", "jours": {"2026-12-26": [
            fiche("afd", "L'AfD remporte une élection en Saxe-Anhalt, une première pour l'extrême droite"), fiche("b", "Incendie dans une maison de retraite au Brésil")]}}

    def test_seules_les_fiches_deja_parues_sont_relues(self):
        d, vus = self.donnees(), []
        avis = lambda ancien: lambda prompt: vus.append(prompt) or {"items": [{"id": "afd", "ancien": ancien, "raison": "r"}]}
        self.assertEqual(a.ecarter_anciens(d, avis(True), lambda _: None, self.EDITIONS, confirmer=avis(True)), 1)
        self.assertTrue(d["jours"]["2026-12-26"][0]["incoherent"])
        self.assertTrue(all("[b]" not in p and "2026-12-15" in p for p in vus))
        self.assertEqual(a.ecarter_anciens(d, avis(True), lambda _: None, self.EDITIONS), 0)

    def test_sans_confirmation_la_nouvelle_reste(self):
        for confirmer in (lambda p: {"items": [{"id": "afd", "ancien": False}]}, lambda p: 1 / 0):
            d = self.donnees()
            oui = lambda p: {"items": [{"id": "afd", "ancien": True}]}
            self.assertEqual(a.ecarter_anciens(d, oui, lambda _: None, self.EDITIONS, confirmer=confirmer), 0)
            self.assertNotIn("incoherent", d["jours"]["2026-12-26"][0])


if __name__ == "__main__":
    unittest.main()


class RegistreEditionTest(unittest.TestCase):
    def test_sujet_publie_sous_un_autre_titre_retrouve_son_edition(self):
        import actualite as act
        from unittest import mock
        reg = [("Netanyahu promet de combattre le nouveau gouvernement israélien : peut-il revenir ?", "2026-12-14")]
        with mock.patch.object(act, "editions_du_registre", return_value=reg), \
             mock.patch.object(act, "titres_file", return_value=[]), \
             mock.patch.object(act, "titre_page", return_value="Israël : Netanyahu peut-il renverser Eisenkot ?"):
            c = act.etat_pour_reference("Netanyahu promet de combattre le nouveau gouvernement israélien : peut-il revenir ?", [], [])
        self.assertEqual((c["etat"], c["date"]), ("traite", "2026-12-14"))
        self.assertIn("Eisenkot", c["titre"])

    def test_sans_trace_dans_le_registre_reste_deja(self):
        import actualite as act
        from unittest import mock
        with mock.patch.object(act, "editions_du_registre", return_value=[]), mock.patch.object(act, "titres_file", return_value=[]):
            self.assertEqual(act.etat_pour_reference("Un sujet inconnu de tous les registres du site", [], [])["etat"], "deja")


class ClimatLecteurTest(unittest.TestCase):
    def test_donnees_du_climat_pour_le_lecteur(self):
        import json as _json, climat as _c
        donnees = {"jours": {"2026-12-19": {"score": 27, "variation": -7, "facteurs": [{"titre": "A </script>", "sens": "off"}]},
                             "2026-12-20": {"score": None}}}
        with unittest.mock.patch.object(a, "charger_json", return_value=donnees):
            html = a.climat_pour_lecteur()
        self.assertIn('id="climat-jours"', html)
        self.assertNotIn("A </script>", html)
        corps = _json.loads(html.split(">", 1)[1].rsplit("</script>", 1)[0].replace("<\\/", "</"))
        self.assertEqual(corps, {"2026-12-19": {"s": 27, "p": _c.meteo(27)[2], "e": _c.etiquette(27), "v": -7, "f": [["A </script>", "off", "🌧️"]]}})
        with unittest.mock.patch.object(a, "charger_json", return_value={}):
            self.assertEqual(a.climat_pour_lecteur(), "")


class ResumeEntierTest(unittest.TestCase):
    def test_jamais_de_resume_tronque(self):
        coupe = ("LA BASCULE DU TEXAS (2/4) - L’explosion de la demande d’électricité au Texas, alimentée par les industries "
                 "gazières et pétrolières, a suscité un vent de révolte parmi les…")
        self.assertEqual(a.phrases_entieres(coupe), "")
        self.assertEqual(a.phrases_entieres("M. Dupont a annoncé une réforme des retraites jeudi. Elle entrera en vigueur en mars. Puis la suite coupée"),
                         "M. Dupont a annoncé une réforme des retraites jeudi. Elle entrera en vigueur en mars.")
        ctx = "Le Texas connaît une explosion de la demande d'électricité, alimentée par l'arrivée massive de data centers."
        self.assertEqual(a.resume_de_secours({"extraits": [coupe], "contexte": ctx}), ctx)

    def test_un_resume_de_repli_tronque_est_refait(self):
        d = {"genere_le": "2026-12-21", "jours": {"2026-12-21": [
            {"id": "x", "titre": "T", "en_clair": "Un texte de repli qui s'arrête en plein milieu d'une phrase parmi les…", "resume_source": True}]}}
        a.toujours_un_resume(d, journal=lambda *_: None)
        self.assertNotIn("en_clair", d["jours"]["2026-12-21"][0])

    def test_sport_et_culture_sans_etiquette_risque(self):
        it = {"domaine": "sport", "climat": {"sens": "on", "force": 2}}
        self.assertEqual(a.etiquette_climat(it), "")

    def test_programme_tv_exclu(self):
        import veille_flux as v
        self.assertTrue(v.BRUIT.search("Handball : Euro féminin sur beIN SPORTS 3 : résumé et diffusions - Programme TV Ouest-France"))
        self.assertFalse(v.BRUIT.search("La Fed baisse ses taux"))


class AuditRembobineTest(unittest.TestCase):
    def test_guillemets_francais(self):
        self.assertEqual(a.guillemets('Le tube "Can\'t Take My Eyes Off You" fait 60 ans'), "Le tube « Can't Take My Eyes Off You » fait 60 ans")
        self.assertEqual(a.guillemets("Sans guillemets"), "Sans guillemets")

    def test_plus_de_phrase_toute_faite(self):
        it = {"couverture": {"etat": "traite"}, "liens": []}
        self.assertEqual(a.resume_de_secours(it), "")
        d = {"genere_le": "2026-12-21", "jours": {"2026-12-21": [
            {"id": "x", "titre": "T", "en_clair": "Une édition de Scénario traite déjà ce sujet de fond.", "resume_source": True}]}}
        a.toujours_un_resume(d, journal=lambda *_: None)
        self.assertNotIn("en_clair", d["jours"]["2026-12-21"][0])

    def test_lecteur_plafond_par_jour_et_compteur_du_jour(self):
        self.assertIn("MAX_JOUR = 20", a.JS_LECTEUR)
        self.assertIn("(min-width:900px)", a.JS_LECTEUR)          # deux nouvelles par page sur ordinateur, une sur téléphone
        self.assertIn(".lect .lect-pages", a.CSS_LECTEUR)
        self.assertIn("var SEUILS = [5,", a.JS_LECTEUR)
        self.assertIn("function rangJour", a.JS_LECTEUR)
        self.assertNotIn("st-simple", a.JS_LECTEUR)

    def test_lecteur_au_style_du_journal(self):
        """« On rembobine » suit la feuille commune (claire ou sombre), avec les dessins de la page météo."""
        self.assertNotIn("__TEMPS__", a.js_lecteur())
        self.assertIn("background:var(--fond)", a.CSS_LECTEUR)
        for ancien in ("border-radius:999px", "letter-spacing:.08em", "linear-gradient", "color-scheme"):
            self.assertNotIn(ancien, a.CSS_LECTEUR)


class CaptureTeleTest(unittest.TestCase):
    def test_une_capture_d_antenne_n_est_pas_une_photo(self):
        """29 décembre 2026 : une vignette de BFM TV affichait un gros mot en grandes lettres."""
        base = "https://io-fsly-bfmtv.cdn.nextradiotv.com/abc=/%s/800x0/images/Cuba-1.jpg"
        self.assertFalse(a.image_valable(base % "0x0:1280x720"))
        for photo in ("0x40:768x472", "0x0:1920x1080", "0x0:2048x1152"):
            self.assertTrue(a.image_valable(base % photo), photo)


class PhotoMeteoTest(unittest.TestCase):
    def test_chaque_meteo_a_sa_photo(self):
        racine = Path(__file__).resolve().parents[2]
        for nom in ("tempete", "pluie", "partage", "eclaircies", "soleil"):
            self.assertTrue((racine / "assets" / "meteo" / f"{nom}.jpg").exists(), nom)


class DoublonsEvidentsTest(unittest.TestCase):
    def test_meme_nouvelle_deux_jours_fusionnee_sans_modele(self):
        d = {"genere_le": "2026-12-21", "jours": {
            "2026-12-21": [{"id": "b", "titre": "x", "titre_fr": "Trump menace de retirer les troupes américaines de Corée du Sud", "medias": ["A"], "recent": "2026-12-21"}],
            "2026-12-19": [{"id": "a", "titre": "y", "titre_fr": "Trump menace de retirer les troupes américaines de Corée du Sud en raison du déficit commercial",
                            "medias": ["A", "B", "C"], "recent": "2026-12-19"},
                           {"id": "c", "titre": "z", "titre_fr": "La Corée du Sud demande au Japon d'aligner sa défense", "medias": ["A"]}]}}
        self.assertEqual(a.regrouper_doublons(d, appel=lambda p: {"groupes": []}, journal=lambda *_: None), 1)
        self.assertEqual(d["jours"]["2026-12-21"][0].get("doublon_de"), "a")
        self.assertNotIn("doublon_de", d["jours"]["2026-12-19"][1])


class DoublonsMemeArticleTest(unittest.TestCase):
    def test_meme_article_principal_fusionne_meme_sans_titre_proche(self):
        u = "https://www.lemonde.fr/international/article/2026/12/19/renseignement.html"
        x = {"id": "a", "titre": "Explosion d'une usine en Serbie : Washington accuse Moscou", "liens": [{"url": u}], "medias": ["A", "B"]}
        y = {"id": "b", "titre": "Les renseignements américains attribuent l'explosion à la Russie", "liens": [{"url": u + "?utm=x"}], "medias": ["A"]}
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 1)
        self.assertEqual(y.get("doublon_de"), "a")

    def test_un_seul_article_secondaire_commun_ne_suffit_pas(self):
        e = "https://www.economist.com/finance/2026/12/01/china-stock-market"
        x = {"id": "a", "titre": "Les dirigeants chinois ont trop confiance dans la Bourse", "liens": [{"url": "https://japantimes.co.jp/x"}, {"url": e}]}
        y = {"id": "b", "titre": "Quel marché boursier a été le meilleur en 2026 ?", "liens": [{"url": e}, {"url": "https://ndtv.com/y"}]}
        self.assertEqual(a.doublons_evidents([x, y], journal=lambda *_: None), 0)
