"""Tests des dossiers (pages par thème) et du regroupement des suites (voir dossiers.py et actualite._rangs_suite)."""
import json
import tempfile
import unittest
from pathlib import Path

import actualite as a
import dossiers as d


def fiche(i, jour, theme="Asie", **kw):
    base = {"id": i, "titre": f"Titre {i}", "titre_fr": f"Titre {i}", "en_clair": f"Résumé {i}.", "theme": theme, "date": jour,
            "medias": ["A", "B"], "liens": [{"source": "A", "url": f"https://a.example/{i}"}, {"source": "A", "url": f"https://a.example/{i}b"}],
            "note": 3, "domaine": "international"}
    base.update(kw)
    return base


def donnees(jours):
    return {"genere_le": max(jours), "jours": jours}


class RangsSuite(unittest.TestCase):
    def test_une_actualite_ordinaire_de_la_veille_n_est_pas_une_suite(self):
        dn = donnees({"2026-12-16": [fiche("a", "2026-12-16")], "2026-12-17": [fiche("b", "2026-12-17")]})
        self.assertEqual(a._rangs_suite(dn), {})

    def test_une_affaire_qui_revient_est_une_suite(self):
        ancienne = fiche("a", "2026-12-15", doublon_de="c")
        gardee = fiche("c", "2026-12-17")
        dn = donnees({"2026-12-15": [ancienne], "2026-12-17": [gardee]})
        self.assertEqual(a._rangs_suite(dn), {"c": 3})

    def test_limite_de_suites_dans_le_bloc_du_jour(self):
        jour = [fiche(f"s{n}", "2026-12-17", medias=list("ABCDEF")) for n in range(4)] + [fiche("n", "2026-12-17")]
        rangs = {f"s{n}": 2 for n in range(4)}
        gardees = a.limiter_suites(jour, rangs)
        self.assertEqual(sum(1 for x in gardees if x["id"].startswith("s")), a.MAX_SUIVIS)
        self.assertIn("n", [x["id"] for x in gardees])

    def test_suite_peu_reprise_ecartee(self):
        jour = [fiche("s", "2026-12-17", medias=["A"], note=2)]
        self.assertEqual(a.limiter_suites(jour, {"s": 2}), [])


class Historique(unittest.TestCase):
    def test_un_doublon_du_meme_jour_disparait_mais_une_etape_reste(self):
        dn = donnees({"2026-12-16": [fiche("a", "2026-12-16", doublon_de="c"), fiche("b", "2026-12-16")],
                      "2026-12-17": [fiche("c", "2026-12-17"), fiche("e", "2026-12-17", doublon_de="f"), fiche("f", "2026-12-17")]})
        histo = {"version": 1, "themes": {"Asie": {"entrees": [d.entree_depuis(fiche("e", "2026-12-17"), "2026-12-17"),
                                                                 d.entree_depuis(fiche("a", "2026-12-15"), "2026-12-15")]}}}
        histo = d.mettre_a_jour_historique(dn, histo)
        ids = {x["id"] for x in histo["themes"]["Asie"]["entrees"]}
        self.assertEqual(ids, {"b", "c", "f", "a"})      # a reste (étape d'un autre jour), e disparaît (même jour que f)

    def test_liens_un_media_une_fois_et_https_seulement(self):
        liens = [{"source": "Le Monde", "url": "https://x/1"}, {"source": "Le Monde", "url": "https://x/2"},
                 {"source": "Autre", "url": "http://x/3"}, {"source": "Libération", "url": "https://x/4"}]
        self.assertEqual([l["source"] for l in d.liens_uniques(liens)], ["Le Monde", "Libération"])

    def test_page_seulement_avec_assez_de_matiere(self):
        peu = {"themes": {"T": {"entrees": [{"date": "2026-12-17"}] * 6}}}
        assez = {"themes": {"T": {"entrees": [{"date": "2026-12-17"}] * 3 + [{"date": "2026-12-16"}] * 3}}}
        self.assertEqual(d.qualifies(peu), [])
        self.assertEqual(d.qualifies(assez), ["T"])


class Pages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self.tmp.name)
        (self.racine / "data").mkdir()
        (self.racine / "sitemap.xml").write_text('<urlset>\n</urlset>\n', encoding="utf-8")
        jours = {f"2026-12-{10 + n}": [fiche(f"f{n}{k}", f"2026-12-{10 + n}") for k in range(2)] for n in range(4)}
        self.donnees = donnees(jours)

    def tearDown(self):
        self.tmp.cleanup()

    def test_page_sous_dossier_signee_et_dans_le_plan_du_site(self):
        d.image_du_dossier = lambda lib, expl, racine=None: ""            # pas de navigateur dans les tests
        publies = d.ecrire(self.donnees, {"Asie": {"explication": "L'actualité de l'Asie."}}, "", racine=self.racine)
        self.assertEqual(publies, ["Asie"])
        page = (self.racine / "dossiers" / "asie.html").read_text(encoding="utf-8")
        self.assertIn('href="../actualite.html"', page)             # liens relatifs remontés d'un niveau
        self.assertIn('href="../assets/logo.svg"', page)
        self.assertIn("Directeur de la publication", page)
        self.assertIn('"publisher"', page)
        self.assertIn("https://lesscenarios.fr/dossiers/asie.html", page)
        self.assertEqual(page.count("<h1>"), 1)
        plan = (self.racine / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("<loc>https://lesscenarios.fr/dossiers/asie.html</loc>", plan)
        self.assertEqual(d.maj_sitemap(plan, {"asie": "2026-12-17"}).count("dossiers/asie.html"), 1)     # idempotent

    def test_pas_de_texte_sans_espace_insecable_avant_deux_points(self):
        self.assertNotIn(" :", d.titre_page("Asie"))
        self.assertIn("\u00a0:", d.titre_page("Asie"))


if __name__ == "__main__":
    unittest.main()
