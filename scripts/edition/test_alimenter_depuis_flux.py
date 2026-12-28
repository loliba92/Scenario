import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alimenter_depuis_flux as al  # noqa: E402
import veille_flux as vf  # noqa: E402

CONTEXTE = ("Le 30 novembre 2026, la droite et l'extrême droite remportent les législatives en Espagne avec 176 sièges "
            "sur 350. Le chef du gouvernement sortant démissionne de la tête de son parti. Les négociations pour une "
            "coalition débutent, le Parti populaire ayant besoin de 10 sièges supplémentaires pour gouverner sans blocage.")
RATIONNEL = ("La question : le Parti populaire peut-il gouverner avec l'extrême droite d'ici 2027 ? L'issue est ouverte car "
             "les deux partis divergent sur l'immigration et les régions, ce qui fragilise tout accord de gouvernement.")


def dossier(**kw):
    d = {"retenu": True, "motif_ecart": None, "note_enjeu": 5, "accroche": "Espagne : la droite et l'extrême droite peuvent-elles gouverner ?",
         "question": "q", "rationnel": RATIONNEL, "contexte": CONTEXTE, "mots_cles": ["Espagne", "Vox", "PP", "Feijóo"],
         "scenarios": {"favorable": "a", "stable": "b", "degrade": "c"}, "a_verifier": "x", "horizon": "court", "registre": vf.GEO}
    d.update(kw)
    return d


def candidat(**kw):
    c = {"id": "x", "rang": 1, "titre_brut": "Spain election result", "score": {"total": 88},
         "medias": ["BBC", "Le Monde", "NPR"], "pays": ["GB", "FR", "US"], "familles": ["actu"],
         "articles": [{"source": "BBC World", "titre": "t1", "lien": "https://www.bbc.com/a", "resume": ""},
                      {"source": "Le Monde — international", "titre": "t2", "lien": "https://www.lemonde.fr/b", "resume": ""},
                      {"source": "NPR", "titre": "t3", "lien": "https://www.npr.org/c", "resume": ""}],
         "dossier": dossier()}
    c.update(kw)
    return c


def distinct(i, **kw):
    """Candidat n° i avec ses propres mots-clés et ses propres articles (sinon les règles de doublon le refusent)."""
    mots = [f"motclé{i}a", f"motclé{i}b", f"motclé{i}c", f"motclé{i}d"]
    arts = [{"source": f"Média{i}{k}", "titre": f"t{i}{k}", "lien": f"https://exemple{i}{k}.fr/a", "resume": ""} for k in range(3)]
    dossier_kw = kw.pop("dossier_kw", {})
    return candidat(articles=arts, dossier=dossier(mots_cles=mots, **dossier_kw), **kw)


def ctx(**kw):
    c = {"publies": [], "connus": [], "themes_recents": {}, "themes_file": {}, "utilises": set(), "fiches": []}
    c.update(kw)
    return c


class PortesTest(unittest.TestCase):
    def test_sujet_solide_passe(self):
        self.assertEqual(al.appliquer_portes(vf.GEO, candidat(), ctx()), (True, ""))

    def test_un_seul_media_refuse(self):
        c = candidat(medias=["BBC"])
        ok, m = al.appliquer_portes(vf.GEO, c, ctx())
        self.assertFalse(ok)
        self.assertIn("porte 1", m)

    def test_un_seul_media_de_fond_accepte_en_sciences(self):
        c = candidat(medias=["Nature"], familles=["recherche"], dossier=dossier(registre=vf.SCIENCES),
                     articles=[{"source": "Nature", "titre": "t", "lien": "https://www.nature.com/x", "resume": ""}])
        self.assertTrue(al.appliquer_portes(vf.SCIENCES, c, ctx())[0])

    def test_issue_fermee_refusee_avec_motif(self):
        c = candidat(dossier=dossier(retenu=False, motif_ecart="résultat déjà connu"))
        ok, m = al.appliquer_portes(vf.GEO, c, ctx())
        self.assertFalse(ok)
        self.assertIn("résultat déjà connu", m)

    def test_enjeu_faible_refuse(self):
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(note_enjeu=2)), ctx())
        self.assertFalse(ok)
        self.assertIn("enjeu", m)

    def test_autre_registre_refuse(self):
        ok, m = al.appliquer_portes(vf.SPORT, candidat(), ctx())
        self.assertFalse(ok)
        self.assertIn("registre", m)

    def test_dossier_incomplet_refuse(self):
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(mots_cles=["a"])), ctx())
        self.assertFalse(ok)
        self.assertIn("mots-clés", m)

    def test_mots_cles_en_lettres_refuses(self):
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(mots_cles=list("Espagne élections"))), ctx())
        self.assertFalse(ok)
        self.assertIn("mots-clés", m)

    def test_contexte_sans_chiffre_refuse(self):
        sans = "Le gouvernement sortant démissionne et les partis de droite négocient une coalition entre eux pour gouverner, " * 3
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(contexte=sans)), ctx())
        self.assertFalse(ok)
        self.assertIn("chiffres", m)

    def test_rationnel_sans_la_question_refuse(self):
        ok, _ = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(rationnel="L'issue est ouverte " * 12)), ctx())
        self.assertFalse(ok)

    def test_doublon_avec_une_edition_publiee_refuse(self):
        c = ctx(publies=["Espagne : la droite et l'extrême droite peuvent-elles gouverner ?"])
        ok, m = al.appliquer_portes(vf.GEO, candidat(), c)
        self.assertFalse(ok)
        self.assertIn("doublon", m)

    def test_article_de_depart_utilise_une_seule_fois(self):
        ok, m = al.appliquer_portes(vf.GEO, candidat(), ctx(utilises={"Spain election result"}))
        self.assertFalse(ok)
        self.assertIn("déjà servi", m)

    def test_le_modele_signale_un_doublon(self):
        c = candidat(dossier=dossier(doublon_de="Pourparlers Ukraine-Russie : un accord de paix est-il possible ?"))
        ok, m = al.appliquer_portes(vf.GEO, c, ctx(connus=["Pourparlers Ukraine-Russie : un accord de paix est-il possible ?"]))
        self.assertFalse(ok)
        self.assertIn("le modèle y voit un doublon", m)

    def test_doublon_de_invente_par_le_modele_ignore(self):
        c = candidat(dossier=dossier(doublon_de="Un titre qui n'existe nulle part dans la file"))
        self.assertTrue(al.appliquer_portes(vf.GEO, c, ctx(connus=["Tout autre sujet sans rapport : budget 2027 ?"]))[0])

    def test_memes_mots_cles_qu_un_sujet_connu(self):
        fiche = {"titre": "Espagne : la droite peut-elle gouverner ?", "mots": al._mots(["Espagne", "Vox", "PP", "Feijóo", "Abascal"]), "urls": set()}
        ok, m = al.appliquer_portes(vf.GEO, candidat(), ctx(fiches=[fiche]))
        self.assertFalse(ok)
        self.assertIn("mêmes mots-clés", m)

    def test_deux_mots_cles_communs_ne_suffisent_pas(self):
        fiche = {"titre": "Autre sujet", "mots": al._mots(["Espagne", "Vox", "Budget", "Retraites"]), "urls": set()}
        self.assertTrue(al.appliquer_portes(vf.GEO, candidat(), ctx(fiches=[fiche]))[0])

    def test_meme_article_de_depart(self):
        fiche = {"titre": "Sujet déjà en file", "mots": set(), "urls": {"https://www.bbc.com/a"}}
        ok, m = al.appliquer_portes(vf.GEO, candidat(), ctx(fiches=[fiche]))
        self.assertFalse(ok)
        self.assertIn("même article de départ", m)

    def test_un_sujet_accepte_devient_reference_pour_les_suivants(self):
        from datetime import date
        data = {"sections": [{"cle": c, "titre": c, "entrees": []} for c in
                             ("geopolitique", "actualite_francaise", "economie", "sciences", "culture", "sport")]}
        mots = ["Espagne", "Vox", "PP", "Feijóo"]
        a = candidat(titre_brut="A", rang=1, dossier=dossier(accroche="Espagne : la droite bascule-t-elle l'Europe d'ici 2027 ?", mots_cles=mots))
        b = candidat(titre_brut="B", rang=2, dossier=dossier(accroche="Vox au pouvoir : que devient l'axe des droites en 2028 ?", mots_cles=mots + ["Abascal"]))
        _, journal = al.traiter(data, {"candidats": [a, b]}, date(2026, 12, 1), True, ctx(stocks={}, ajouts={}, fiches=[]))
        self.assertEqual([x["decision"] for x in journal], ["ajouté", "écarté"])
        self.assertIn("mêmes mots-clés", journal[1]["motif"])

    def test_theme_sature_refuse(self):
        c = candidat(dossier=dossier(accroche="IA : la bulle des valorisations peut-elle éclater en 2027 ?"))
        ok, m = al.appliquer_portes(vf.GEO, c, ctx(themes_file={"ia": 2}))
        self.assertFalse(ok)
        self.assertIn("porte 5", m)

    def test_sans_dossier_refuse(self):
        self.assertFalse(al.appliquer_portes(vf.GEO, candidat(dossier=None), ctx())[0])


class DomaineDeterminePartLeModeleTest(unittest.TestCase):
    def test_le_domaine_vient_du_dossier(self):
        self.assertEqual(al.domaine_du_dossier(dossier(registre=vf.ECO)), vf.ECO)

    def test_accents_et_variantes_acceptes(self):
        for brut, attendu in (("géopolitique", vf.GEO), ("Économie", vf.ECO), ("Actualité française", vf.FRANCE),
                              ("SCIENCES", vf.SCIENCES), (" sport ", vf.SPORT), ("politique", vf.FRANCE)):
            self.assertEqual(al.domaine_du_dossier(dossier(registre=brut)), attendu, brut)

    def test_aucun_ou_inconnu_ou_sans_dossier(self):
        for d in (dossier(registre="aucun"), dossier(registre="n-importe-quoi"), dossier(registre=vf.FUTUR), None):
            self.assertIsNone(al.domaine_du_dossier(d))

    def doc(self, candidats):
        return {"candidats": candidats}

    def test_un_classement_global_range_chaque_sujet_dans_son_domaine(self):
        from datetime import date
        from types import SimpleNamespace  # noqa: F401
        data = {"sections": [{"cle": c, "titre": c, "entrees": []} for c in
                             ("geopolitique", "actualite_francaise", "economie", "sciences", "culture", "sport")]}
        c1 = distinct(1, titre_brut="A", rang=1, dossier_kw={"registre": vf.ECO, "accroche": "Taux : la BCE peut-elle baisser les taux en 2027 ?"})
        c2 = distinct(2, titre_brut="B", rang=2, dossier_kw={"registre": vf.SPORT, "accroche": "Rugby : le Tournoi peut-il devenir payant d'ici 2028 ?"})
        c3 = distinct(3, titre_brut="C", rang=3, dossier_kw={"registre": "aucun", "accroche": "Une météo capricieuse ce week-end sur la France ?"})
        ajoutes, journal = al.traiter(data, self.doc([c1, c2, c3]), date(2026, 11, 30), True, ctx(stocks={}, ajouts={}, fiches=[]))
        self.assertEqual([x["domaine"] for x in journal], [vf.ECO, vf.SPORT, None])
        self.assertEqual([x["decision"] for x in journal], ["ajouté", "ajouté", "écarté"])
        self.assertIn("aucun de nos domaines", journal[2]["motif"])

    def test_plafond_de_rythme_par_domaine(self):
        from datetime import date
        data = {"sections": [{"cle": c, "titre": c, "entrees": []} for c in
                             ("geopolitique", "actualite_francaise", "economie", "sciences", "culture", "sport")]}
        accroches = ["Ormuz : le détroit peut-il rester ouvert jusqu'en 2027 ?",
                     "Taïwan : une blocus chinois est-il possible avant 2028 ?",
                     "Soudan : un cessez-le-feu durable peut-il tenir en 2027 ?"]
        cs = [distinct(i, titre_brut=f"T{i}", rang=i + 1, dossier_kw={"registre": vf.GEO, "accroche": a}) for i, a in enumerate(accroches)]
        _, journal = al.traiter(data, self.doc(cs), date(2026, 11, 30), True, ctx(stocks={}, ajouts={}, fiches=[]))
        self.assertEqual([x["decision"] for x in journal], ["ajouté", "ajouté", "écarté"])
        self.assertIn("limite", journal[2]["motif"])


class ImportanceTest(unittest.TestCase):
    def data(self):
        return {"sections": [{"cle": c, "titre": c, "entrees": []} for c in
                             ("geopolitique", "actualite_francaise", "economie", "sciences", "culture", "sport")]}

    def test_importance_4_passe_malgre_un_enjeu_faible(self):
        self.assertEqual(al.appliquer_portes(vf.GEO, candidat(dossier=dossier(note_enjeu=1, importance=4)), ctx()), (True, ""))
        self.assertFalse(al.appliquer_portes(vf.GEO, candidat(dossier=dossier(note_enjeu=1, importance=2)), ctx())[0])

    def test_importance_3_demande_un_enjeu_de_2(self):
        self.assertTrue(al.appliquer_portes(vf.GEO, candidat(dossier=dossier(note_enjeu=2, importance=3)), ctx())[0])
        self.assertFalse(al.appliquer_portes(vf.GEO, candidat(dossier=dossier(note_enjeu=1, importance=3)), ctx())[0])

    def test_importance_4_passe_outre_le_theme_deja_present_pas_l_importance_3(self):
        accroche = "Chine : Taïwan peut-il subir un blocus avant 2028 ?"
        theme = vf.theme_de(accroche + " Spain election result")
        self.assertTrue(theme)
        saturé = ctx(themes_recents={theme: 3})
        self.assertTrue(al.appliquer_portes(vf.GEO, candidat(dossier=dossier(importance=5, accroche=accroche)), saturé)[0])
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(importance=3, accroche=accroche)), saturé)
        self.assertFalse(ok)
        self.assertIn("porte 5", m)

    def test_les_importants_passent_outre_le_plafond_de_rythme_et_en_premier(self):
        accroches = ["Ormuz : le détroit peut-il rester ouvert jusqu'en 2027 ?",
                     "Taïwan : un blocus chinois est-il possible avant 2028 ?",
                     "Soudan : un cessez-le-feu durable peut-il tenir en 2027 ?",
                     "Liban : un accord de paix est-il possible avant 2028 ?"]
        cs = [distinct(i, titre_brut=f"T{i}", rang=i + 1,
                       dossier_kw={"registre": vf.GEO, "accroche": a, "importance": 5 if i >= 2 else 1})
              for i, a in enumerate(accroches)]
        _, journal = al.traiter(self.data(), {"candidats": cs}, date(2026, 11, 30), True, ctx(stocks={}, ajouts={}, fiches=[]))
        par_titre = {x["titre_brut"]: x["decision"] for x in journal}
        self.assertEqual((par_titre["T2"], par_titre["T3"]), ("ajouté", "ajouté"))     # importance 5 : toujours ajoutés
        self.assertEqual([x["titre_brut"] for x in journal][:2], ["T2", "T3"])         # et traités en premier

    def test_garde_fou_sur_le_nombre_de_forces(self):
        accroches = [f"Sujet {chr(65 + i)} : la décision {chr(65 + i)} peut-elle changer d'ici 2028 ?" for i in range(al.MAX_FORCES_PAR_PASSAGE + 2)]
        cs = [distinct(i, titre_brut=f"F{i}", rang=i + 1, dossier_kw={"registre": vf.GEO, "accroche": a, "importance": 5})
              for i, a in enumerate(accroches)]
        _, journal = al.traiter(self.data(), {"candidats": cs}, date(2026, 11, 30), True, ctx(stocks={}, ajouts={}, fiches=[]))
        self.assertLessEqual(sum(1 for x in journal if x["decision"] == "ajouté"), al.MAX_FORCES_PAR_PASSAGE + 2)


class PeremptionTest(unittest.TestCase):
    def donnees(self):
        def e(i, **kw):
            base = {"type": "sujet", "id": i, "titre": f"Sujet {i} ?", "statut": "a_traiter", "validation": "valide",
                    "note": al.PREFIXE_PROVENANCE + " du 2026-11-10 ...", "ajoute_le": "2026-11-10"}
            base.update(kw)
            return base
        return {"sections": [{"cle": "sport", "titre": "sport", "entrees": [
            e("vieux-flux"),                                             # à périmer
            e("recent-flux", ajoute_le="2026-11-25"),                    # 6 jours : reste valide
            e("vieux-ancien", note="Ajouté automatiquement (recherche OpenRouter)"),   # ancienne méthode : intact
            e("vieux-publie", statut="publie"),                          # publié : intact
            e("deja-a-valider", validation="a_valider"),                 # déjà à valider : intact
            e("sans-date", ajoute_le=None)]}]}

    def test_seul_le_vieux_sujet_des_flux_est_perime(self):
        d = self.donnees()
        res = al.perimer(d, date(2026, 12, 1))
        self.assertEqual([i for i, _ in res], ["vieux-flux"])
        etat = {x["id"]: x["validation"] for x in d["sections"][0]["entrees"]}
        self.assertEqual(etat, {"vieux-flux": "a_valider", "recent-flux": "valide", "vieux-ancien": "valide",
                                "vieux-publie": "valide", "deja-a-valider": "a_valider", "sans-date": "valide"})

    def test_la_note_dit_pourquoi(self):
        d = self.donnees()
        al.perimer(d, date(2026, 12, 1))
        note = d["sections"][0]["entrees"][0]["note"]
        self.assertIn("Repassé « à valider » le 2026-12-01", note)
        self.assertTrue(note.startswith(al.PREFIXE_PROVENANCE))

    def test_idempotent(self):
        d = self.donnees()
        al.perimer(d, date(2026, 12, 1))
        self.assertEqual(al.perimer(d, date(2026, 12, 2)), [])

    def test_la_limite_est_stricte(self):
        d = self.donnees()
        d["sections"][0]["entrees"][1]["ajoute_le"] = "2026-11-17"   # exactement 14 jours au 1er décembre
        self.assertNotIn("recent-flux", [i for i, _ in al.perimer(d, date(2026, 12, 1))])

    def test_un_sujet_perime_n_est_plus_eligible_pour_la_routine(self):
        import sujets as sj
        d = self.donnees()
        al.perimer(d, date(2026, 12, 1))
        self.assertFalse(sj.eligible(d["sections"][0]["entrees"][0]))


class ProvenanceTest(unittest.TestCase):
    def test_sources_un_article_par_media_avec_adresse(self):
        s = al.sources_de_depart(candidat())
        self.assertEqual(len(s), 3)
        self.assertTrue(all(x["url"].startswith("https://") for x in s))

    def test_note_dit_d_ou_vient_le_sujet(self):
        from datetime import date
        n = al.provenance(candidat(), vf.GEO, date(2026, 11, 30))
        self.assertTrue(n.startswith(al.PREFIXE_PROVENANCE))
        for mot in ("aucune recherche web", "BBC", "https://www.bbc.com/a", "88/100"):
            self.assertIn(mot, n)

    def test_pas_de_point_virgule_dans_les_sources(self):  # séparateur de la vue Markdown (incident du 30 novembre)
        c = candidat(articles=[{"source": "Le Monde — politique", "titre": "La droite divisée ; Philippe refuse la primaire",
                                "lien": "https://exemple.fr/a", "resume": ""}])
        titre = al.sources_de_depart(c)[0]["titre"]
        self.assertNotIn(";", titre)
        self.assertEqual(titre, "Le Monde — La droite divisée, Philippe refuse la primaire")



class PageSeulementTest(unittest.TestCase):
    """Les passages de 08:00, 13:00 et 18:00 rafraîchissent la page « L'actualité » sans toucher à la file de sujets."""

    def passage(self, *args):
        import json
        import os
        import tempfile
        from unittest import mock
        doc = {"sources": {"articles_lus": 10, "en_panne": [], "configurees": 3}, "candidats": [], "fusions": [], "deja_traites": []}
        ajoutes = [{"section": "Sport", "accroche": "Un sujet"}]
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "x"}), \
                mock.patch.object(al, "CANDIDATS_JSON", Path(d) / "c.json"), \
                mock.patch.object(al.sj, "load_synced", return_value=({}, None)), \
                mock.patch.object(al.cd, "editions_publiees", return_value=[]), \
                mock.patch.object(al, "perimer", return_value=[]), \
                mock.patch.object(al, "themes_en_attente", return_value=[]), \
                mock.patch.object(al, "fiches_existantes", return_value={}), \
                mock.patch.object(al.sj, "sujets", return_value=[]), \
                mock.patch.object(al.sj, "titres_retires", return_value=[]), \
                mock.patch.object(al.sj, "prochains", return_value=[]), \
                mock.patch.object(al.vf, "themes_recents", return_value=[]), \
                mock.patch.object(al.vf, "veille", return_value=doc), \
                mock.patch.object(al.vf, "problematiser"), \
                mock.patch.object(al, "traiter", return_value=(ajoutes, [])) as traiter, \
                mock.patch.object(al.sj, "save_both") as sauve, \
                mock.patch.object(al.ht, "write_run_summary") as resume, \
                mock.patch.object(al.ht, "update_hot_topics_history", return_value={}) as histo, \
                mock.patch.object(al.ht, "update_dashboard_card") as carte, \
                mock.patch.object(al, "ajouter_prochains_au_resume"), mock.patch("builtins.print"):
            code = al.main(list(args))
            ecrit = (Path(d) / "c.json").exists()
        return code, ecrit, traiter, sauve, resume, histo, carte

    def test_page_seulement_relit_la_veille_et_ne_touche_a_rien_d_autre(self):
        code, ecrit, traiter, sauve, resume, histo, carte = self.passage("--page-seulement")
        self.assertEqual(code, 0)
        self.assertTrue(ecrit)                                  # data/veille-candidats.json : c'est lui qui nourrit la page
        self.assertTrue(traiter.call_args.args[3])              # traiter() en simulation : rien n'est ajouté à la file
        for appel in (sauve, resume, histo, carte):
            appel.assert_not_called()

    def test_passage_complet_inchange(self):
        code, ecrit, traiter, sauve, resume, histo, carte = self.passage()
        self.assertEqual(code, 0)
        self.assertFalse(traiter.call_args.args[3])
        for appel in (sauve, resume, histo, carte):
            appel.assert_called_once()


class TestMemeAffaire(unittest.TestCase):
    RECENTS = ["Le Pérou frappe un port de Bolivie : vers une guerre ? . Pérou . Bolivie . frappe . port", "Bolivie : qui gagnera la présidentielle ? . Bolivie . élection"]

    def test_le_code_repere_puis_le_modele_tranche(self):
        titre, mots = "La frappe du port en Bolivie peut-elle unir le continent ?", ["Bolivie", "frappe", "port", "réactions"]
        vus = []
        oui = al.meme_affaire(titre, mots, self.RECENTS, set(), lambda t, p: vus.append(p) or 1)
        self.assertTrue(oui.startswith("Le Pérou frappe"))
        self.assertEqual(len(vus[0]), 1)                                       # l'élection, autre sujet du même pays, n'est même pas proposée
        self.assertIsNone(al.meme_affaire(titre, mots, self.RECENTS, set(), lambda t, p: 0))
        self.assertIsNone(al.meme_affaire(titre, mots, self.RECENTS, {"Bolivie"}, lambda t, p: 1))      # nom trop courant : pas de rapprochement

    def test_modele_en_panne_pas_de_repetition(self):
        def panne(t, p):
            raise TimeoutError
        self.assertIsNotNone(al.meme_affaire("Frappe du port en Bolivie : quelles suites ?", ["Bolivie", "frappe", "port"], self.RECENTS, set(), panne))


if __name__ == "__main__":
    unittest.main()


class TexteAVerifierTest(unittest.TestCase):
    def test_une_liste_du_modele_devient_un_texte(self):
        self.assertEqual(al.texte_a_verifier(["Nombre exact de prisonniers.", "Calendrier précis", ""]),
                         "Nombre exact de prisonniers ; Calendrier précis")

    def test_un_texte_reste_un_texte_et_le_reste_est_ignore(self):
        self.assertEqual(al.texte_a_verifier("  À chiffrer  "), "À chiffrer")
        for vide in (None, "", "   ", [], [""], 12, {"a": 1}):
            self.assertIsNone(al.texte_a_verifier(vide))

