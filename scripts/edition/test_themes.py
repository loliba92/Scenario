import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import themes as t  # noqa: E402


def it(id_, titre, date="2026-12-08", theme=None, note=1, medias=("Le Monde",), origine=None):
    x = {"id": id_, "titre": titre, "titre_fr": titre, "domaine": "politique-institutions", "score": 1, "medias": list(medias), "liens": [],
         "date": date, "note": note, "recent": date + "T08:00:00Z", "en_clair": "Un résumé pour comprendre.",
         "couverture": {"etat": "non", "raison": "fait"}}
    if theme is not None:
        x["theme"], x["theme_origine"] = theme, origine or "modele"
    return x


class ClassementTest(unittest.TestCase):
    def test_mots_cles_de_repli(self):
        self.assertEqual(t.theme_local(it("a", "Le budget 2027 adopté sans motion de censure")), "Budget et impôts")
        self.assertEqual(t.theme_local(it("b", "Nvidia et les puces vers la Chine")), "Intelligence artificielle")
        self.assertEqual(t.theme_local(it("c", "Le PSG gagne son match")), "")

    def test_modele_limite_a_la_liste_fixe(self):
        items = [it("a", "x"), it("b", "y"), it("c", "z")]

        def appel(_prompt):
            return {"items": [{"id": "a", "theme": "Budget et impôts"}, {"id": "b", "theme": "Un thème inventé"}, {"id": "c", "theme": "aucun"}]}
        bilan = t.attribuer(items, appel)
        self.assertEqual((items[0]["theme"], items[0]["theme_origine"]), ("Budget et impôts", "modele"))
        self.assertEqual(items[1]["theme_origine"], "mots-cles")            # réponse invalide : le repli prend le relais
        self.assertEqual((items[2]["theme"], items[2]["theme_origine"]), ("", "modele"))
        self.assertEqual(bilan, {"modele": 2, "mots_cles": 1})

    def test_modele_en_panne_repli_mots_cles(self):
        def appel(_p):
            raise OSError("réseau")
        items = [it("a", "Le budget de l'État")]
        t.attribuer(items, appel, journal=lambda *_: None)
        self.assertEqual((items[0]["theme"], items[0]["theme_origine"]), ("Budget et impôts", "mots-cles"))

    def test_deja_classe_par_le_modele_pas_reclasse(self):
        x = it("a", "Le budget", theme="Santé", origine="modele")
        t.attribuer([x], lambda p: {"items": []})
        self.assertEqual(x["theme"], "Santé")

    def test_le_prompt_donne_la_liste_fixe(self):
        p = t.prompt_themes([it("a", "x")])
        for lib in t.LIBELLES:
            self.assertIn(lib, p)


class HistoriqueTest(unittest.TestCase):
    def test_compte_par_date_d_actualite(self):
        c = t.compter([it("a", "x", "2026-12-08", "Santé"), it("b", "y", "2026-12-08", ""), it("c", "z", "2026-12-09", "Santé")], "2026-12-09")
        self.assertEqual(c["2026-12-08"], {"total": 2, "themes": {"Santé": 1}})
        self.assertEqual(c["2026-12-09"]["total"], 1)

    def test_ecrit_conserve_les_anciens_jours_et_elague(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "themes.json"
            f.write_text(json.dumps({"jours": {"2026-12-01": {"total": 9, "themes": {"Santé": 2}}, "2026-01-01": {"total": 3, "themes": {}}}}))
            h = t.maj_historique([it("a", "x", "2026-12-09", "Santé")], "2026-12-09", f)
            self.assertIn("2026-12-01", h["jours"])               # ancien jour gardé tel quel
            self.assertNotIn("2026-01-01", h["jours"])            # plus de 90 jours : élagué
            self.assertEqual(json.loads(f.read_text())["jours"]["2026-12-09"]["themes"], {"Santé": 1})


def histo(par_jour):
    """par_jour : {date: (total, {theme: n})}"""
    return {"jours": {j: {"total": tot, "themes": th} for j, (tot, th) in par_jour.items()}}


class AnalyseTest(unittest.TestCase):
    JOURS = ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]

    def base(self, budget, ukr, sante):
        return histo({j: (20, {"Budget et impôts": budget[i], "Ukraine et Russie": ukr[i], "Santé": sante[i]}) for i, j in enumerate(self.JOURS)})

    def test_hausse_baisse_stable(self):
        h = self.base([1, 1, 1, 6, 8], [6, 6, 5, 1, 1], [3, 3, 3, 3, 3])
        r = t.analyse(h, "2026-12-08")
        tend = {x["libelle"]: x["tendance"] for x in r["themes"]}
        self.assertEqual(tend, {"Budget et impôts": "monte", "Ukraine et Russie": "baisse", "Santé": "stable"})

    def test_trop_tot_sans_assez_de_jours(self):
        h = histo({"2026-12-07": (20, {"Budget et impôts": 4, "Santé": 4, "Ukraine et Russie": 4}), "2026-12-08": (20, {"Budget et impôts": 5, "Santé": 4, "Ukraine et Russie": 4})})
        r = t.analyse(h, "2026-12-08")
        self.assertFalse(r["suffisant"])
        self.assertTrue(all(x["tendance"] == "tot" for x in r["themes"]))

    def test_journee_trop_pauvre_ignoree(self):
        h = self.base([2, 2, 2, 2, 2], [2, 2, 2, 2, 2], [2, 2, 2, 2, 2])
        h["jours"]["2026-12-07"]["total"] = 2
        self.assertNotIn("2026-12-07", t.analyse(h, "2026-12-08")["jours"])

    def test_moins_de_trois_themes_pas_de_bloc(self):
        h = histo({j: (20, {"Budget et impôts": 3, "Santé": 3}) for j in self.JOURS})
        self.assertIsNone(t.analyse(h, "2026-12-08"))
        self.assertEqual(t.bloc_html(None, [], lambda x: ""), "")


class PageTest(unittest.TestCase):
    def donnees(self):
        themes_ = ["Budget et impôts", "Santé", "Ukraine et Russie", "Budget et impôts", "Santé", "Ukraine et Russie", "Budget et impôts"]
        items = [it(f"i{n}", f"Sujet numéro {n} sur un thème", "2026-12-08", themes_[n % 7], note=5 - n % 4) for n in range(14)]
        for k, x in enumerate(items):
            x["theme"] = themes_[k % 7]
        return {"genere_le": "2026-12-08", "sources": {}, "jours": {"2026-12-08": items}}

    def test_bloc_dans_la_page_avant_le_fil(self):
        h = a.rendre_contenu(self.donnees())
        self.assertIn('id="themes"', h)
        self.assertLess(h.index('id="themes"'), h.index('id="le-fil"'))
        self.assertIn("Les thèmes du moment", h)
        self.assertIn('data-theme="budget-et-impots"', h)           # chaque carte porte son thème
        self.assertIn("De quoi parle-t-on ?", h)

    def test_filtre_par_theme_dans_le_script(self):
        h = a.rendre_contenu(self.donnees())
        self.assertIn("th-voir", h)
        self.assertIn("data-theme", h)
        self.assertIn('id="th-actif"', h)
        self.assertIn("searchParams.set('theme', th)", h)

    def test_pas_assez_de_themes_pas_de_bloc(self):
        d = {"genere_le": "2026-12-08", "sources": {}, "jours": {"2026-12-08": [it(f"i{n}", f"Sujet {n}", theme="") for n in range(8)]}}
        self.assertNotIn('id="themes"', a.rendre_contenu(d))

    def test_classer_themes_ne_reclasse_pas_un_meme_sujet_deux_fois(self):
        x = it("a", "Le budget de l'État", "2026-12-08")
        y = {**x, "date": "2026-12-08"}
        d = {"genere_le": "2026-12-09", "sources": {}, "jours": {"2026-12-08": [x], "2026-12-09": [y]}}
        with tempfile.TemporaryDirectory() as tmp:
            from unittest import mock
            with mock.patch.object(t, "HISTORIQUE", Path(tmp) / "t.json"):
                a.classer_themes(d, avec_modele=False, ecrire=False)
        self.assertEqual(d["jours"]["2026-12-08"][0]["theme"], d["jours"]["2026-12-09"][0]["theme"])


if __name__ == "__main__":
    unittest.main()
