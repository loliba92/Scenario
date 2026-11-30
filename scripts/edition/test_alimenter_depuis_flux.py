import sys
import unittest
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


def ctx(**kw):
    c = {"publies": [], "connus": [], "themes_recents": {}, "themes_file": {}, "utilises": set()}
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

    def test_grand_futur_exige_un_horizon_long(self):
        c = candidat(dossier=dossier(registre=vf.FUTUR, horizon="court"))
        self.assertIn("horizon", al.appliquer_portes(vf.FUTUR, c, ctx())[1])
        c = candidat(dossier=dossier(registre=vf.FUTUR, horizon="long"))
        self.assertTrue(al.appliquer_portes(vf.FUTUR, c, ctx())[0])

    def test_dossier_incomplet_refuse(self):
        ok, m = al.appliquer_portes(vf.GEO, candidat(dossier=dossier(mots_cles=["a"])), ctx())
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

    def test_theme_sature_refuse(self):
        c = candidat(dossier=dossier(accroche="IA : la bulle des valorisations peut-elle éclater en 2027 ?"))
        ok, m = al.appliquer_portes(vf.GEO, c, ctx(themes_file={"ia": 2}))
        self.assertFalse(ok)
        self.assertIn("porte 5", m)

    def test_sans_dossier_refuse(self):
        self.assertFalse(al.appliquer_portes(vf.GEO, candidat(dossier=None), ctx())[0])


class VerificationDuDomaineTest(unittest.TestCase):
    def test_le_modele_deplace_un_sujet_vers_son_vrai_domaine(self):
        self.assertEqual(al.registre_verifie(vf.SCIENCES, dossier(registre=vf.ECO)), vf.ECO)

    def test_meme_domaine_inchange(self):
        self.assertEqual(al.registre_verifie(vf.GEO, dossier()), vf.GEO)

    def test_registre_inconnu_ou_sans_dossier_inchange(self):
        self.assertEqual(al.registre_verifie(vf.GEO, dossier(registre="n-importe-quoi")), vf.GEO)
        self.assertEqual(al.registre_verifie(vf.GEO, None), vf.GEO)

    def test_le_grand_futur_ne_donne_ni_ne_recoit(self):
        self.assertEqual(al.registre_verifie(vf.FUTUR, dossier(registre=vf.GEO)), vf.FUTUR)
        self.assertEqual(al.registre_verifie(vf.GEO, dossier(registre=vf.FUTUR)), vf.GEO)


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
        for s in al.sources_de_depart(candidat(titre_brut="a ; b")):
            self.assertNotIn(" ; ", s["titre"].replace("a ; b", ""))


if __name__ == "__main__":
    unittest.main()
