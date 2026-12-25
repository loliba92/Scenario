import unittest

import climat
import climat_page as p

HISTO = {"jours": {
    "2026-12-11": {"score": 32, "etiquette": "Prudence", "variation": None, "cote": "off", "facteurs": []},
    "2026-12-12": {"score": 34, "etiquette": "Prudence", "variation": 2, "cote": "off",
                   "facteurs": [{"id": "un-sujet", "titre": "Un sujet qui pèse", "sens": "off"}]}}}
DONNEES = {"genere_le": "2026-12-12", "jours": {}}


MOTS = ["Séisme", "Budget", "Grève", "Finale", "Grenouille", "Exposition"]       # titres courts et différents : pas fusionnés comme doublons


class ClimatPageTest(unittest.TestCase):
    def test_liens_vers_les_actualites_portent_la_page(self):
        self.assertIn(["un-sujet"], [f[:1] for j in p.generales(HISTO, list(HISTO["jours"])).values() for f in j["f"]])
        self.assertIn("a.href = 'actualite.html#n-' + f[0]", p.JS_DOMAINES)

    def test_page_complete(self):
        h = p.rendre_page(DONNEES, HISTO)
        for attendu in ("<h1>La météo de l'actu</h1>", 'id="climat"', 'id="methode"', ">Méthode<", 'href="climat.html"'):
            self.assertIn(attendu, h)
        self.assertNotIn("{{", h)

    def test_sans_score_la_page_le_dit(self):
        h = p.contenu(DONNEES, {"jours": {}})
        self.assertIn("Pas assez d'actualités", h)

    def test_actualites_lues_portent_leur_note(self):
        donnees = {"genere_le": "2026-12-12", "jours": {"2026-12-12": [
            {"id": "a", "titre": "Une attaque", "domaine": "international", "medias": ["x"] * 25, "liens": [], "climat": {"sens": "off", "facteur": "attaque"}},
            {"id": "b", "titre": "Hors sujet", "domaine": "culture-divertissement", "medias": [], "liens": []}]}}
        h = p.actualites_lues(donnees)
        self.assertIn("3/10", h)
        self.assertNotIn("Hors sujet", h)

    def test_par_theme_garde_les_themes_assez_fournis_hors_culture(self):
        def it(i, theme, sens, dom="international"):
            return {"id": f"{theme}-{i}", "titre": MOTS[i] + f" ({theme})", "domaine": dom, "theme": theme, "date": "2026-12-12",
                    "medias": ["x"] * 5, "note": 3, "liens": [], "climat": {"sens": sens, "facteur": "avis du modèle"}}
        jour = [it(i, "Asie", "off" if i < 4 else "on") for i in range(6)] + [it(i, "Cinéma", "on", "culture-divertissement") for i in range(6)] \
            + [it(i, "Rare", "on") for i in range(3)]
        lignes = p.scores_par_theme({"genere_le": "2026-12-12", "jours": {"2026-12-12": jour}})
        self.assertEqual([l["theme"] for l in lignes], ["Asie"])
        self.assertLess(lignes[0]["score"], 50)
        h = p.par_theme({"genere_le": "2026-12-12", "jours": {"2026-12-12": jour}})
        self.assertIn('href="dossiers/asie.html"', h)
        self.assertIn('class="th-c"', h)                                  # une carte météo par thème
        self.assertIn(p.climat.note_html(lignes[0]["score"]), h)

    def test_sitemap_ajoute_puis_met_a_jour(self):
        base = "<urlset>\n</urlset>"
        un = p.maj_sitemap(base, "2026-12-12")
        self.assertEqual(un.count(p.URL), 1)
        deux = p.maj_sitemap(un, "2026-12-13")
        self.assertEqual(deux.count(p.URL), 1)
        self.assertIn("<lastmod>2026-12-13</lastmod>", deux)


class MeteoDomainesTest(unittest.TestCase):
    def test_un_domaine_fourni_a_sa_note(self):
        its = [{"id": f"s{n}", "date": "2026-12-23", "domaine": "international", "titre": f"Sujet {n}", "medias": ["Le Monde"], "climat": {"sens": "off"}}
               for n in range(p.MIN_PAR_THEME)]
        d = p.donnees_domaines({"genere_le": "2026-12-23T07:00:00+01:00", "jours": {"2026-12-23": its}})
        fiche = d["2026-12-23"]["international"]
        self.assertEqual((fiche["s"], fiche["g"]), (30, 3))
        self.assertIn('id="domaines"', p.meteo_domaines({"genere_le": "2026-12-23T07:00:00+01:00", "jours": {"2026-12-23": its}}))


class TuilesTest(unittest.TestCase):
    def test_france_international_puis_les_trois_plus_lourds(self):
        jour = {"politique-institutions": {"p": 5}, "economie-entreprises": {"p": 2}, "sciences-environnement": {"p": 9},
                "culture-divertissement": {"p": 7}, "international": {"p": 1}}
        self.assertEqual(p.tuiles(jour), ["france", "international", "sciences-environnement", "culture-divertissement",
                                          "politique-institutions"])


class GeneraleTest(unittest.TestCase):
    def test_la_note_du_haut_suit_le_jour(self):
        g = p.generales({"jours": {"2026-12-22": {"score": 12, "variation": None}, "2026-12-23": {"score": 28, "variation": 16}}},
                        ["2026-12-23", "2026-12-22"])
        self.assertNotEqual(g["2026-12-23"]["g"], g["2026-12-22"]["g"])
        self.assertGreater(g["2026-12-23"]["v"], 0)


class PlusTotTest(unittest.TestCase):
    def test_une_actualite_sortie_du_fil_reste_sur_la_carte_avec_sa_date(self):
        donnees = {"jours": {"2026-12-23": [{"id": "en-ligne"}]}}
        entrees = [{"id": "en-ligne", "date": "2026-12-23", "titre": "Encore dans le fil"},
                   {"id": "italie", "date": "2026-12-17", "titre": "L'Italie interdit les réseaux aux moins de 13 ans", "liens": [{"url": "https://x.fr/a"}]}]
        anciennes = p.plus_tot(donnees, entrees, [])
        self.assertEqual([x["id"] for x in anciennes], ["italie"])
        self.assertIn("17 déc.", p._bloc_plus_tot(anciennes))


class FranceTest(unittest.TestCase):
    def test_un_fait_francais_compte_meme_sans_le_mot_france(self):
        presse = ["20 Minutes", "BFM TV", "Le Monde", "NDTV"]
        self.assertTrue(p.concerne_france({"domaine": "politique-institutions", "titre_fr": "Le télépaiement des contraventions suspendu", "medias": presse}))
        self.assertTrue(p.concerne_france({"domaine": "sciences-environnement", "titre_fr": "Fuite de données", "en_clair": "Le site Amendes.gouv.fr est touché.", "medias": ["X"]}))
        self.assertFalse(p.concerne_france({"domaine": "international", "titre_fr": "Enquête à Dakar", "en_clair": "Le président de l'Assemblée nationale est visé.", "medias": ["RFI"]}))


class PeuDeSujetsTest(unittest.TestCase):
    def test_moins_de_cinq_nouvelles_pas_de_note(self):
        its = [{"id": f"s{n}", "date": "2026-12-23", "domaine": "international", "titre": f"Sujet {n}", "medias": ["Le Monde"], "climat": {"sens": "on"}} for n in range(4)]
        self.assertEqual(p.donnees_domaines({"genere_le": "2026-12-23", "jours": {"2026-12-23": its}}), {})


class NoteThemeTest(unittest.TestCase):
    def donnees(self, n):
        def f(i, theme, sens, quand):
            return {"id": f"{theme}{i}{quand}", "theme": theme, "recent": quand, "date": quand[:10], "medias": ["x"] * 5, "climat": {"sens": sens, "force": 2}}
        jour = [f(i, "IA", "off", "2026-12-24T07:00:00+01:00") for i in range(n)] + [f(i, "Autre", "on", "2026-12-24T06:00:00+01:00") for i in range(4)]
        hier = [f(i, "IA", "on", "2026-12-23T01:00:00+01:00") for i in range(3)]
        return {"genere_le": "2026-12-24", "jours": {"2026-12-24": jour, "2026-12-23": hier}}

    def test_24_heures_et_tendance_avec_la_barre_d_hier(self):
        r = p.note_theme(self.donnees(5), "IA", 90)
        self.assertEqual((r["fenetre"], r["n24"]), ("24h", 5))
        self.assertEqual((r["score"], r["tendance"]), (30, -4))

    def test_trop_peu_d_actualites_garde_les_7_jours_et_le_dit(self):
        r = p.note_theme(self.donnees(1), "IA", 90)
        self.assertEqual((r["score"], r["fenetre"], r["tendance"]), (90, "7j", None))


class FranceTest(unittest.TestCase):
    def test_un_sujet_francais_sort_de_l_international(self):
        self.assertTrue(p.concerne_france({"domaine": "international", "titre_fr": "Macron au Liban", "medias": ["BBC"]}))
        self.assertFalse(p.concerne_france({"domaine": "international", "titre_fr": "Frappes sur Kiev", "medias": ["Le Monde"]}))
        self.assertFalse(p.concerne_france({"domaine": "sport", "titre_fr": "Paris gagne", "medias": ["Le Monde"]}))


if __name__ == "__main__":
    unittest.main()
