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


class SourcesTest(unittest.TestCase):
    def test_tableau_complet_et_coherent(self):
        self.assertGreaterEqual(len(vf.SOURCES), 120)
        for s in vf.SOURCES:
            self.assertIn(s["famille"], vf.AGE_MAX_JOURS)
            self.assertTrue(s["registres"])
            s["url"].encode("ascii")
        self.assertEqual(len({s["url"] for s in vf.SOURCES}), len(vf.SOURCES), "flux en double")

    def test_chaque_registre_a_des_sources(self):
        for r in vf.REGISTRES:
            self.assertGreaterEqual(len(vf.sources_du_registre(r)), 8, r)

    def test_grand_futur_sans_generalistes(self):
        noms = {s["nom"] for s in vf.sources_du_registre(vf.FUTUR)}
        self.assertNotIn("Libération", noms)
        self.assertIn("Nature", noms)

    def test_medias_regroupes(self):
        medias = {s["media"] for s in vf.SOURCES}
        self.assertIn("The Conversation", medias)
        self.assertNotIn("The Conversation France", medias)
        self.assertEqual(len([m for m in medias if m.startswith("BBC")]), 1)

    def test_source_en_panne_signalee(self):
        def lecteur(s):
            return None if s["nom"] == "Libération" else []
        _, pannes = vf.lire_sources(vf.sources_du_registre(None), lecteur)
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
        n = vf.noter(g[0], vf.GEO, {}, NOW)
        self.assertEqual(n["medias"], ["Le Monde", "Libération"])

    def test_fusion_meme_evenement_en_deux_langues(self):
        fr = {"titre": "Législatives : Pedro Sánchez démissionne de la tête du PSOE", "articles": []}
        en = {"titre": "Spain's Sanchez resigns as Socialist leader", "articles": []}
        fr["articles"] = [art(fr["titre"], "Le Monde")]
        en["articles"] = [art(en["titre"], "BBC", langue="en", pays="GB"), art("Sanchez quits after loss", "NPR", langue="en")]
        fr["_racines"] = en["_racines"] = set()
        autre = {"titre": "Fusion nucléaire industrie", "articles": [art("Fusion nucléaire industrie", "Nature")], "_racines": set()}
        res = vf.fusionner_par_entites([fr, en, autre])
        self.assertEqual(len(res), 2)
        self.assertEqual(sorted(len(g["articles"]) for g in res), [1, 3])

    def test_fusion_sans_reaction_en_chaine(self):
        a = {"titre": "x", "articles": [art("Un Duterte Kristersson accord", "A"), art("Duterte Kristersson suite", "B")], "_racines": set()}
        b = {"titre": "y", "articles": [art("Un Duterte procès", "C")], "_racines": set()}
        c = {"titre": "z", "articles": [art("Un Kristersson budget", "D")], "_racines": set()}
        res = vf.fusionner_par_entites([a, b, c])
        self.assertTrue(all(len(g["articles"]) <= 4 for g in res))
        self.assertEqual(sum(len(g["articles"]) for g in res), 4)

    def test_nom_trop_courant_ne_fusionne_pas(self):
        gs = [{"titre": t, "articles": [art(f"Un {t} Zelensky", f"M{i}")], "_racines": set()}
              for i, t in enumerate(["aaaa", "bbbb", "cccc", "dddd", "eeee", "ffff"])]
        self.assertEqual(len(vf.fusionner_par_entites(gs)), 6)


class AffectationTest(unittest.TestCase):
    def groupe(self, titre, medias):
        arts = [art(titre, m, regs=r, jours=0) for m, r in medias]
        return {"titre": titre, "articles": arts, "_racines": set()}

    def test_un_sujet_va_dans_un_seul_registre(self):
        g = self.groupe("Election Espagne", [("Le Monde", ("geopolitique", "france")), ("BBC", ("geopolitique",)),
                                              ("Challenges", ("economie",)), ("RFI", ("geopolitique",))])
        res = vf.affecter_registres([g])
        self.assertEqual(g["registre_affecte"], vf.GEO)
        self.assertEqual([len(res[r]) for r in (vf.GEO, vf.ECO, vf.FRANCE)], [1, 0, 0])

    def test_generaliste_seul_sans_rubrique_non_affecte(self):
        g = self.groupe("Grand titre", [("France Info", ("tous",)), ("20 Minutes", ("tous",)), ("BFM TV", ("tous",))])
        res = vf.affecter_registres([g])
        self.assertIsNone(g["registre_affecte"])
        self.assertTrue(all(not v for v in res.values()))

    def test_une_seule_rubrique_ne_suffit_pas(self):
        g = self.groupe("Sujet", [("Le Monde", ("sport",)), ("France Info", ("tous",))])
        vf.affecter_registres([g])
        self.assertIsNone(g["registre_affecte"])

    def test_egalite_prefere_l_ordre_des_registres(self):
        g = self.groupe("Sujet", [("A", ("economie", "geopolitique")), ("B", ("economie", "geopolitique"))])
        vf.affecter_registres([g])
        self.assertEqual(g["registre_affecte"], vf.GEO)

    def test_grand_futur_prend_les_sujets_de_fond(self):
        arts = [art("Demographie 2050 vieillissement", "The Conversation", "fond", regs=("grand-futur", "economie")),
                art("Demographie 2050 vieillissement", "Le Monde", "fond", regs=("grand-futur", "economie"))]
        res = vf.affecter_registres([{"titre": "x", "articles": arts, "_racines": set()}])
        self.assertEqual(len(res[vf.FUTUR]), 1)
        self.assertEqual(len(res[vf.ECO]), 1)

    def test_grand_futur_exclut_la_nouvelle_du_jour(self):
        meds = [("The Conversation", "fond")] + [(m, "actu") for m in ("A", "B", "C", "D")]
        arts = [art("Election Espagne droite", m, f, regs=("grand-futur", "geopolitique")) for m, f in meds]
        res = vf.affecter_registres([{"titre": "x", "articles": arts, "_racines": set()}])
        self.assertEqual(len(res[vf.FUTUR]), 0)

    def test_veille_jour_un_document_par_registre(self):
        def lecteur(src):
            if src["nom"] in ("Le Monde — international", "BBC World"):
                return [art("Election Espagne droite victoire Vox", src["media"], regs=tuple(src["registres"]))]
            return []
        docs = vf.veille_jour(date(2026, 11, 30), lecteur=lecteur, editions=[])
        self.assertEqual(set(docs), set(vf.REGISTRES))
        self.assertEqual(len(docs[vf.GEO]["candidats"]), 1)
        self.assertEqual(sum(len(d["candidats"]) for r, d in docs.items() if r != vf.GEO), 0)
        self.assertEqual(vf.valider_candidats(docs[vf.GEO]), [])


class PrioritesTest(unittest.TestCase):
    def test_plus_de_medias_et_de_pays_plus_de_score(self):
        gros = groupes([art("Duterte proces CPI ouverture", m, langue="en", pays=p, regs=("geopolitique",))
                        for m, p in (("BBC", "GB"), ("NPR", "US"), ("Al Jazeera", "QA"), ("Le Monde", "FR"))])[0]
        petit = groupes([art("Estonie frontiere Russie fermeture", "RFI", regs=("geopolitique",)),
                         art("Estonie frontiere Russie fermeture", "Le Figaro", regs=("geopolitique",))])[0]
        a = vf.noter(gros, vf.GEO, {}, NOW)["score"]["total"]
        b = vf.noter(petit, vf.GEO, {}, NOW)["score"]["total"]
        self.assertGreater(a, b)
        self.assertLessEqual(a, 100)

    def test_theme_sature_penalise(self):
        g1 = groupes([art("Nvidia IA bulle valorisations", "Le Monde"), art("Nvidia IA bulle valorisations", "BBC")])[0]
        g2 = groupes([art("Demographie vieillissement mondial 2050", "Le Monde"), art("Demographie vieillissement mondial 2050", "BBC")])[0]
        a = vf.noter(g1, vf.ECO, {"ia": 3}, NOW)
        b = vf.noter(g2, vf.ECO, {"ia": 3}, NOW)
        self.assertEqual(a["theme"], "ia")
        self.assertEqual(a["score"]["nouveaute"], 0)
        self.assertEqual(b["score"]["nouveaute"], 10)

    def test_fond_prime_pour_grand_futur(self):
        fond = groupes([art("Demographie vieillissement horizon 2050", "The Conversation", "fond", regs=("grand-futur",))])[0]
        actu = groupes([art("Match championnat classement journee", "RFI", regs=("grand-futur",))])[0]
        self.assertGreater(vf.noter(fond, vf.FUTUR, {}, NOW)["score"]["profondeur"],
                           vf.noter(actu, vf.FUTUR, {}, NOW)["score"]["profondeur"])

    def test_titre_isole_non_retenable_sauf_fond(self):
        seul = vf.noter(groupes([art("Sujet isole unique texte", "RFI")])[0], vf.GEO, {}, NOW)
        fond = vf.noter(groupes([art("Sujet isole unique texte", "Nature", "recherche")])[0], vf.SCIENCES, {}, NOW)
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
        cl = vf.prioriser(groupes(arts), vf.GEO, {}, NOW)
        return vf.candidats_json(cl, vf.GEO, 2, ["X"], 10, date(2026, 11, 30))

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
        p = vf.prompt_problematique(d["candidats"], "geopolitique", date(2026, 11, 30))
        for mot in ("réellement ouverte", "La question :", "favorable", d["candidats"][0]["id"]):
            self.assertIn(mot, p)

    def test_bloc_vide_sans_candidat(self):
        d = self.doc()
        d["candidats"] = []
        self.assertEqual(vf.bloc_prompt(d), "")
        self.assertIn("BBC", vf.bloc_prompt(self.doc()))


if __name__ == "__main__":
    unittest.main()
