import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import veille_flux as vf  # noqa: E402

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Espagne : la droite gagne les elections</title><link>http://a/1</link>
<pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate><description>&lt;p&gt;Resume&lt;/p&gt;</description></item>
<item><title>  </title></item></channel></rss>"""
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Productivite et IA</title><link href="http://b/2"/><updated>2026-11-29T08:00:00Z</updated>
<summary>Texte</summary></entry></feed>"""


def racines(t):
    return {w[:5] for w in t.lower().split() if len(w) >= 5}


def art(titre, media, famille="actu", langue="fr", pays="FR", regs=("tous",), jours=0, resume=""):
    return {"titre": titre, "source": media, "media": media, "famille": famille, "langue": langue, "pays": pays,
            "registres": set(regs), "date": NOW - timedelta(days=jours), "lien": "", "resume": resume}


def groupes(arts, **kw):
    g = vf.regrouper(arts, racines=racines, min_communes=2, part=0.5)
    return g


class ParserTest(unittest.TestCase):
    def test_rss(self):
        r = vf.parser_flux(RSS)
        self.assertEqual((len(r), r[0]["resume"], r[0]["lien"]), (1, "Resume", "http://a/1"))

    def test_atom(self):
        r = vf.parser_flux(ATOM)
        self.assertEqual((r[0]["titre"], r[0]["lien"]), ("Productivite et IA", "http://b/2"))

    def test_xml_invalide(self):
        with self.assertRaises(Exception):
            vf.parser_flux(b"<html>pas du xml")


class FluxCompresseTest(unittest.TestCase):
    def test_flux_compresse_sans_l_avoir_demande_est_lu(self):
        import gzip
        from unittest import mock

        class Reponse:
            def __init__(self, octets):
                self.octets = octets

            def read(self):
                return self.octets

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False
        source = {"nom": "Test", "url": "http://exemple.test/flux", "famille": "actu", "registres": "F", "langue": "fr", "pays": "FR", "media": "Test"}
        with mock.patch.object(vf, "urlopen", return_value=Reponse(gzip.compress(RSS))):
            articles = vf.lire_source(source, NOW)
        self.assertEqual(len(articles), 1)
        self.assertIn("Espagne", articles[0]["titre"])


class BruitTest(unittest.TestCase):
    def test_appels_aux_dons_et_revues_de_presse_sont_ecartes(self):
        for titre in ("APPEL AUX DONS DÉCEMBRE – LES-CRISES A BESOIN DE VOUS !", "Revue de presse du 08/12/2026"):
            self.assertTrue(vf.BRUIT.search(titre), titre)
        self.assertFalse(vf.BRUIT.search("Gaza : il y a trois ans, ma famille récoltait des olives"))


class SourcesTest(unittest.TestCase):
    def test_tableau_complet_et_coherent(self):
        self.assertGreaterEqual(len(vf.SOURCES), 120)
        for s in vf.SOURCES:
            self.assertIn(s["famille"], vf.AGE_MAX_JOURS)
            self.assertTrue(s["registres"])
            s["url"].encode("ascii")
        self.assertEqual(len({s["url"] for s in vf.SOURCES}), len(vf.SOURCES), "flux en double")

    def test_chaque_domaine_a_des_flux_de_rubrique(self):
        for r in vf.DOMAINES:
            self.assertGreaterEqual(sum(1 for x in vf.SOURCES if r in x["registres"]), 8, r)

    def test_medias_regroupes(self):
        medias = {s["media"] for s in vf.SOURCES}
        self.assertIn("The Conversation", medias)
        self.assertNotIn("The Conversation France", medias)
        self.assertEqual(len([m for m in medias if m.startswith("BBC")]), 1)

    def test_source_en_panne_signalee(self):
        def lecteur(s):
            return None if s["nom"] == "Libération" else []
        _, pannes = vf.lire_sources(vf.SOURCES, lecteur)
        self.assertEqual(pannes, ["Libération"])

    def test_bruit_ecarte(self):
        for t in ("Cyber Monday : 15 aspirateurs à prix DINGUES", "Quiz : testez-vous", "Black Friday 2026"):
            self.assertTrue(vf.BRUIT.search(t), t)
        self.assertFalse(vf.BRUIT.search("Espagne : la droite gagne les élections"))


class RegroupementTest(unittest.TestCase):
    def test_meme_sujet_regroupe_et_media_compte_une_fois(self):
        arts = [art("Espagne droite elections victoire", "Le Monde"),
                art("Espagne elections droite Vox pouvoir", "Libération"),
                art("Espagne elections droite Vox gauche", "Le Monde"),
                art("Estonie ferme frontiere Russie tensions", "RFI")]
        g = groupes(arts)
        self.assertEqual(len(g), 2)
        n = vf.noter(g[0], {}, NOW)
        self.assertEqual(n["medias"], ["Le Monde", "Libération"])


class FusionParLeModeleTest(unittest.TestCase):
    def groupes(self):
        a = {"titre": "Spain election result", "articles": [art("Spain election result", "BBC", langue="en", pays="GB")], "_racines": set()}
        b = {"titre": "Législatives en Espagne : la droite l'emporte", "articles": [art("Législatives Espagne droite", "Le Monde")], "_racines": set()}
        c = {"titre": "Fusion nucléaire : la promesse tenue ?", "articles": [art("Fusion nucléaire", "Nature", "recherche")], "_racines": set()}
        return [a, b, c]

    def test_deux_langues_un_seul_evenement(self):
        res, f = vf.appliquer_fusions(self.groupes(), [["g1", "g2"]])
        self.assertEqual(len(res), 2)
        self.assertEqual(sorted(len(g["articles"]) for g in res), [1, 2])
        self.assertEqual(len(f), 1)

    def test_identifiants_inconnus_ou_repetes_ignores(self):
        res, f = vf.appliquer_fusions(self.groupes(), [["g1", "g9"], ["g2", "g2"], ["g3"], "n'importe quoi", ["g1", "g2"], ["g2", "g3"]])
        self.assertEqual(len(res), 2)   # g1+g2 ; g3 reste seul (g2 déjà pris)
        self.assertEqual(len(f), 1)

    def test_fusion_trop_grosse_refusee(self):
        gs = self.groupes()
        gs[0]["articles"] = [art("x", f"M{i}") for i in range(vf.MAX_ARTICLES_FUSIONNES)]
        res, f = vf.appliquer_fusions(gs, [["g1", "g2"]])
        self.assertEqual((len(res), len(f)), (3, 0))

    def test_prompt_de_fusion_prudent(self):
        p = vf.prompt_fusion([{"id": "g1", "titre": "Spain election", "medias": 4}])
        for mot in ("MÊME événement", "En cas de doute, ne regroupe pas", "[g1]"):
            self.assertIn(mot, p)

    def test_veille_applique_les_fusions_du_modele(self):
        def lecteur(src):
            r = tuple(src["registres"])
            if src["nom"] in ("Le Monde — international", "Le Figaro — international"):
                return [art("Espagne : la droite remporte les législatives", src["media"], regs=r)]
            if src["nom"] in ("BBC World", "The Guardian — monde"):
                return [art("Feijóo formera un gouvernement avec l'extrême droite", src["media"], langue="en", pays="GB", regs=r)]
            return []
        sans = vf.veille(date(2026, 12, 1), lecteur=lecteur, editions=[])
        avec = vf.veille(date(2026, 12, 1), lecteur=lecteur, editions=[],
                         fusion=lambda items: [[i["id"] for i in items]] if len(items) > 1 else [])
        self.assertEqual(len(sans["candidats"]), 2)
        self.assertEqual(len(avec["candidats"]), 1)
        self.assertEqual(len(avec["fusions"]), 1)
        self.assertGreater(avec["candidats"][0]["score"]["couverture"], sans["candidats"][0]["score"]["couverture"])

    def test_demander_fusions_lit_la_reponse(self):
        self.assertEqual(vf.demander_fusions([], "m", "k", appeler=lambda p, m, k: {"groupes": [["g1", "g2"]]}), [["g1", "g2"]])
        self.assertEqual(vf.demander_fusions([], "m", "k", appeler=lambda p, m, k: ({"groupes": []}, {})), [])
        self.assertEqual(vf.demander_fusions([], "m", "k", appeler=lambda p, m, k: {}), [])


class MotsClesTest(unittest.TestCase):
    def test_un_texte_est_decoupe_et_non_eclate_en_lettres(self):
        self.assertEqual(vf.liste_mots_cles("Espagne, élections législatives 2026 ; PP Vox\nAbascal"),
                         ["Espagne", "élections législatives 2026", "PP Vox", "Abascal"])

    def test_liste_nettoyee_sans_doublon(self):
        self.assertEqual(vf.liste_mots_cles([" Vox ", "vox", "a", "Feijóo"]), ["Vox", "Feijóo"])

    def test_valeur_inattendue(self):
        self.assertEqual(vf.liste_mots_cles(None), [])
        self.assertEqual(vf.liste_mots_cles(42), [])

    def test_importance_bornee_et_par_defaut_a_1(self):
        for brut, attendu in ((9, 5), (0, 1), ("4", 4), (None, 1), ("x", 1)):
            self.assertEqual(vf._dossier_propre({"importance": brut})["importance"], attendu)

    def test_sujet_important_refuse_est_redemande_avec_obligation_de_problematique(self):
        d = JsonTest().doc()
        ident = d["candidats"][0]["id"]
        premiere = {"dossiers": [{"id": ident, "importance": 5, "retenu": False, "motif_ecart": "fait divers", "registre": "aucun"}]}
        seconde = {"dossiers": [{"id": ident, "importance": 4, "retenu": True, "registre": "geopolitique",
                                 "rationnel": "La question : les suites seront-elles judiciaires ?",
                                 "mots_cles": "a, b, c, d", "scenarios": {"favorable": "a", "stable": "b", "degrade": "c"}}]}
        prompts, reponses = [], [premiere, seconde]
        vf.problematiser(d, 1, "m", "k", date(2026, 12, 1), appeler=lambda p, m, k: (prompts.append(p), reponses.pop(0))[1])
        self.assertEqual(len(prompts), 2)
        self.assertIn("MISSION PRIORITAIRE", prompts[1])
        doss = d["candidats"][0]["dossier"]
        self.assertTrue(doss["retenu"])
        self.assertEqual(doss["importance"], 5)         # on garde la note la plus haute

    def test_sujet_deja_examine_la_veille_n_est_pas_redemande_au_modele(self):
        d = JsonTest().doc()
        ident = d["candidats"][0]["id"]
        ancien = vf._dossier_propre({"importance": 5, "retenu": False, "motif_ecart": "x", "registre": "aucun"})
        appels = []
        vf.problematiser(d, 1, "m", "k", date(2026, 12, 1), appeler=lambda p, m, k: appels.append(p), connus={ident: ancien})
        self.assertEqual(appels, [])                       # ni première demande, ni demande forcée
        self.assertEqual(d["dossiers_reutilises"], 1)
        self.assertEqual(d["candidats"][0]["dossier"]["importance"], 5)

    def test_sujet_peu_important_refuse_n_est_pas_redemande(self):
        d = JsonTest().doc()
        ident = d["candidats"][0]["id"]
        rep = {"dossiers": [{"id": ident, "importance": 1, "retenu": False, "motif_ecart": "anecdote", "registre": "aucun"}]}
        prompts = []
        vf.problematiser(d, 1, "m", "k", date(2026, 12, 1), appeler=lambda p, m, k: (prompts.append(p), rep)[1])
        self.assertEqual(len(prompts), 1)

    def test_dossier_recu_avec_mots_cles_en_texte(self):
        d = JsonTest().doc()
        rep = {"dossiers": [{"id": d["candidats"][0]["id"], "retenu": True, "rationnel": "La question : x ?",
                             "mots_cles": "Duterte, CPI, Philippines, justice internationale",
                             "scenarios": {"favorable": "a", "stable": "b", "degrade": "c"}}]}
        vf.problematiser(d, 1, "m", "k", date(2026, 12, 1), appeler=lambda p, m, k: rep)
        self.assertEqual(d["candidats"][0]["dossier"]["mots_cles"], ["Duterte", "CPI", "Philippines", "justice internationale"])


class ClassementGlobalTest(unittest.TestCase):
    def test_un_seul_classement_tous_domaines_melanges(self):
        def lecteur(src):
            if src["nom"] == "Le Monde — international":
                return [art("Election Espagne droite victoire Vox", src["media"], regs=tuple(src["registres"]))]
            if src["nom"] == "Le Monde — sport":
                return [art("Rugby France Afrique Sud victoire essai", src["media"], regs=tuple(src["registres"]))]
            if src["nom"] in ("BBC World", "BBC — science"):
                return [art("Election Espagne droite victoire Vox", src["media"], langue="en", pays="GB", regs=tuple(src["registres"]))]
            return []
        doc = vf.veille(date(2026, 11, 30), lecteur=lecteur, editions=[])
        self.assertEqual(doc["registre"], vf.TOUS)
        titres = [c["titre_brut"] for c in doc["candidats"]]
        self.assertEqual(len(titres), 1)  # le sujet de sport n'a qu'un média : il n'est pas retenable
        self.assertEqual(vf.valider_candidats(doc), [])

    def test_le_score_ne_depend_pas_du_domaine(self):
        g = groupes([art("Sujet commun rubrique", "Le Monde", regs=("sport",)), art("Sujet commun rubrique", "BBC", regs=("sport",))])[0]
        h = groupes([art("Sujet commun rubrique", "Le Monde", regs=("economie",)), art("Sujet commun rubrique", "BBC", regs=("economie",))])[0]
        self.assertEqual(vf.noter(g, {}, NOW)["score"], vf.noter(h, {}, NOW)["score"])

    def test_la_rubrique_n_est_qu_un_indice(self):
        g = groupes([art("Sujet commun rubrique", "Le Monde", regs=("sport",)), art("Sujet commun rubrique", "BBC", regs=("sport", "economie"))])[0]
        n = vf.noter(g, {}, NOW)
        self.assertEqual(n["registres_probables"][0], "sport")
        self.assertNotIn("registre_affecte", n)

    def test_prompt_de_qualification_demande_les_doublons(self):
        d = JsonTest().doc()
        p = vf.prompt_problematique(d["candidats"], date(2026, 12, 1), ["Le sujet déjà en file ?"])
        for mot in ("doublon_de", "TITRES DÉJÀ EN FILE OU PUBLIÉS", "- Le sujet déjà en file ?"):
            self.assertIn(mot, p)

    def test_doublon_de_est_nettoye(self):
        d = JsonTest().doc()
        rep = {"dossiers": [{"id": d["candidats"][0]["id"], "retenu": False, "doublon_de": "null"}]}
        vf.problematiser(d, 1, "m", "k", date(2026, 12, 1), appeler=lambda p, m, k: rep)
        self.assertIsNone(d["candidats"][0]["dossier"]["doublon_de"])

    def test_prompt_demande_de_determiner_le_domaine_d_apres_le_contenu(self):
        d = JsonTest().doc()
        p = vf.prompt_problematique(d["candidats"], date(2026, 11, 30))
        for mot in ("décide d'abord à quel domaine", "d'après son contenu", "aucun", "geopolitique", "sport"):
            self.assertIn(mot, p)

    def test_candidat_oublie_par_le_modele_est_redemande_une_fois(self):
        d = JsonTest().doc()
        d["candidats"] = [dict(d["candidats"][0], id="a", rang=1), dict(d["candidats"][0], id="b", rang=2)]
        reponses = [{"dossiers": [{"id": "a", "retenu": False}]},          # « b » oublié
                    {"dossiers": [{"id": "b", "retenu": False}]}]
        vf.problematiser(d, 2, "m", "k", date(2026, 11, 30), appeler=lambda p, m, k: reponses.pop(0))
        self.assertTrue(all(c.get("dossier") for c in d["candidats"]))

    def test_dossiers_par_lots(self):
        d = JsonTest().doc()
        d["candidats"] = [dict(d["candidats"][0], id=f"x{i}", rang=i + 1) for i in range(5)]
        appels = []

        def appeler(prompt, m, k):
            appels.append(prompt)
            return {"dossiers": []}
        vf.problematiser(d, 5, "m", "k", date(2026, 11, 30), appeler=appeler, lot=2)
        self.assertEqual(len(appels), 6)  # 3 lots, redemandés une fois puisque le modèle ne répond rien


class PrioritesTest(unittest.TestCase):
    def test_plus_de_medias_et_de_pays_plus_de_score(self):
        gros = groupes([art("Duterte proces CPI ouverture", m, langue="en", pays=p, regs=("geopolitique",))
                        for m, p in (("BBC", "GB"), ("NPR", "US"), ("Al Jazeera", "QA"), ("Le Monde", "FR"))])[0]
        petit = groupes([art("Estonie frontiere Russie fermeture", "RFI", regs=("geopolitique",)),
                         art("Estonie frontiere Russie fermeture", "Le Figaro", regs=("geopolitique",))])[0]
        a = vf.noter(gros, {}, NOW)["score"]["total"]
        b = vf.noter(petit, {}, NOW)["score"]["total"]
        self.assertGreater(a, b)
        self.assertLessEqual(a, 100)

    def test_theme_sature_penalise(self):
        g1 = groupes([art("Nvidia IA bulle valorisations", "Le Monde"), art("Nvidia IA bulle valorisations", "BBC")])[0]
        g2 = groupes([art("Demographie vieillissement mondial 2050", "Le Monde"), art("Demographie vieillissement mondial 2050", "BBC")])[0]
        a = vf.noter(g1, {"ia": 3}, NOW)
        b = vf.noter(g2, {"ia": 3}, NOW)
        self.assertEqual(a["theme"], "ia")
        self.assertEqual(a["score"]["nouveaute"], 0)
        self.assertEqual(b["score"]["nouveaute"], 15)

    def test_analyse_de_fond_rapporte_des_points_de_profondeur(self):
        fond = groupes([art("Demographie vieillissement horizon 2050", "The Conversation", "fond")])[0]
        actu = groupes([art("Match championnat classement journee", "RFI")])[0]
        self.assertGreater(vf.noter(fond, {}, NOW)["score"]["profondeur"], vf.noter(actu, {}, NOW)["score"]["profondeur"])

    def test_titre_isole_non_retenable_sauf_fond(self):
        seul = vf.noter(groupes([art("Sujet isole unique texte", "RFI")])[0], {}, NOW)
        fond = vf.noter(groupes([art("Sujet isole unique texte", "Nature", "recherche")])[0], {}, NOW)
        self.assertFalse(vf.retenable(seul))
        self.assertTrue(vf.retenable(fond))

    def test_themes_recents_sur_14_jours(self):
        ed = [("2026-11-29", "Nvidia : la bulle de l'IA ?"), ("2026-11-20", "OpenAI IPO"), ("2026-10-01", "IA et emploi")]
        self.assertEqual(vf.themes_recents(ed, date(2026, 12, 1)), {"ia": 2})

    def test_deja_traite_ecarte(self):
        g = groupes([art("Fusion nucleaire industrie decennie promesse", "Nature", "fond")])
        nouveaux, vus = vf.ecarter_deja_traites(g, ["Fusion nucleaire : industrie decennie promesse"], meme=lambda a, b: racines(a) & racines(b) and len(racines(a) & racines(b)) >= 2)
        self.assertEqual((len(nouveaux), len(vus)), (0, 1))


class JsonTest(unittest.TestCase):
    def doc(self):
        arts = [art("Duterte proces CPI ouverture", m, langue="en", pays=p, regs=("geopolitique",))
                for m, p in (("BBC", "GB"), ("NPR", "US"))]
        cl = vf.prioriser(groupes(arts), {}, NOW)
        return vf.candidats_json(cl, 2, ["X"], 10, date(2026, 11, 30))

    def test_schema_valide(self):
        d = self.doc()
        self.assertEqual(vf.valider_candidats(d), [])
        self.assertEqual(d["candidats"][0]["rang"], 1)
        self.assertEqual(d["sources"]["en_panne"], ["X"])

    def test_schema_detecte_les_manques(self):
        d = self.doc()
        del d["candidats"][0]["score"]
        self.assertTrue(vf.valider_candidats(d))

    def test_dossier_exige_la_question(self):
        d = self.doc()
        rep = {"dossiers": [{"id": d["candidats"][0]["id"], "retenu": True, "rationnel": "L'issue est ouverte",
                             "scenarios": {"favorable": "a", "stable": "b", "degrade": "c"}}]}
        vf.problematiser(d, 1, "m", "k", date(2026, 11, 30), appeler=lambda p, m, k: rep)
        dossier = d["candidats"][0]["dossier"]
        self.assertFalse(dossier["retenu"])
        self.assertEqual(vf.valider_candidats(d), [])

    def test_dossier_valide_accepte(self):
        d = self.doc()
        rep = ({"dossiers": [{"id": d["candidats"][0]["id"], "retenu": True, "accroche": "Duterte : jugé ?",
                              "rationnel": "La question : sera-t-il condamné d'ici 2028 ?",
                              "scenarios": {"favorable": "a", "stable": "b", "degrade": "c"}, "mots_cles": ["CPI"]}]}, {})
        vf.problematiser(d, 1, "m", "k", date(2026, 11, 30), appeler=lambda p, m, k: rep)
        self.assertTrue(d["candidats"][0]["dossier"]["retenu"])
        self.assertEqual(vf.valider_candidats(d), [])

    def test_prompt_contient_les_regles(self):
        d = self.doc()
        p = vf.prompt_problematique(d["candidats"], date(2026, 11, 30))
        for mot in ("réellement ouverte", "La question :", "favorable", d["candidats"][0]["id"]):
            self.assertIn(mot, p)

    def test_bloc_vide_sans_candidat(self):
        d = self.doc()
        d["candidats"] = []
        self.assertEqual(vf.bloc_prompt(d), "")
        self.assertIn("BBC", vf.bloc_prompt(self.doc()))


class DatesNeRapprochentPasTest(unittest.TestCase):
    def test_une_loi_datee_et_une_photo_datee_restent_separees(self):
        import veille_flux
        titres = ["Loi du 16 décembre 2026 visant à améliorer les missions d'expert judiciaire", "APOD: 2026 December 23 – The Missing Corpse"]
        self.assertEqual(len(veille_flux.regrouper([{"titre": t, "source": t[:4]} for t in titres])), 2)



class DateFutureTest(unittest.TestCase):
    def test_un_article_date_de_demain_est_d_aujourd_hui(self):
        from datetime import datetime, timedelta, timezone
        maintenant = datetime.now(timezone.utc)
        self.assertEqual(vf._date((maintenant + timedelta(days=1)).isoformat()).date(), maintenant.date())
        hier = maintenant - timedelta(days=1)
        self.assertEqual(vf._date(hier.isoformat()), hier)


class PlacesFranceTest(unittest.TestCase):
    def test_un_sujet_francais_entre_avec_un_score_plus_bas(self):
        def g(titre, score, medias=2):
            return {"titre": titre, "score": {"total": score}, "medias": list(range(medias)), "articles": [{"resume": ""}]}
        classes = [g("Sommet à Pékin", 80), g("Élection au Brésil", 58), g("Grève à la SNCF", 46), g("Macron reçoit un invité", 40),
                   g("Budget : Matignon tranche", 45, medias=1)]
        self.assertEqual([x["titre"] for x in vf.places_france(classes, 1, 20)], ["Sommet à Pékin", "Grève à la SNCF"])
        self.assertEqual(len(vf.places_france(classes, 1, 0)), 1)



class LargeurImageTest(unittest.TestCase):
    def test_la_plus_grande_version_de_la_meme_photo(self):
        media = lambda u, l: f'<media:content url="{u}" width="{l}"/>'
        flux = ('<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item><title>T</title><link>https://x/a</link>'
                + media("https://i/p/1.jpg?width=140", 140) + media("https://i/p/1.jpg?width=700", 700) + media("https://i/autre/2.jpg", 900)
                + "</item></channel></rss>").encode()
        self.assertEqual(vf.parser_flux(flux)[0]["image"], "https://i/p/1.jpg?width=700")


class ArticlesDuTitre(unittest.TestCase):
    def test_l_article_du_titre_passe_devant(self):
        autres = [{"titre": f"Springer Nature websites offline after cyberattack {n}"} for n in range(9)]
        vrai = {"titre": "Bercy annonce un vol de données sur le site du cadastre"}
        proche = {"titre": "Le cadastre victime d'un vol de données"}
        ordre = vf.articles_du_titre_d_abord({"titre": vrai["titre"], "articles": autres + [proche, vrai]})
        self.assertEqual(ordre[:2], [vrai, proche])


class PlacesCulture(unittest.TestCase):
    def groupe(self, rang, registre, famille="actu"):
        return {"rang": rang, "titre": f"Sujet {rang}", "registres_probables": [registre], "familles": [famille], "articles": [{"lien": f"https://x.fr/{rang}", "resume": ""}]}

    def test_une_revue_seule_entre_si_elle_est_choisie_et_jamais_plus_de_trois(self):
        tous = [self.groupe(1, "geopolitique")] + [self.groupe(n, "culture") for n in range(2, 8)] + [self.groupe(8, "sport"), self.groupe(9, "culture", "fond")]
        proposes = []

        def choisir(sujets):
            proposes.extend(x["id"] for x in sujets)
            return ["c7", "inconnu", "c3", "c4", "c5"]
        gardes = vf.places_culture(tous, tous[:1], choisir)
        self.assertEqual(proposes, ["c2", "c3", "c4", "c5", "c6", "c7"])          # ni sport, ni émission de fond, ni sujet déjà retenu
        self.assertEqual([g["rang"] for g in gardes], [1, 3, 7])
        self.assertEqual(vf.places_culture(tous, tous[:1], lambda s: []), tous[:1])


if __name__ == "__main__":
    unittest.main()
