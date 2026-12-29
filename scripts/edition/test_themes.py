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
        self.assertEqual(t.theme_local(it("a", "Le budget 2027 adopté par l'Assemblée sans motion de censure")), "Budget de la France")
        self.assertEqual(t.theme_local(it("b", "Nvidia et les puces vers la Chine")), "Intelligence artificielle")
        # le thème ne vaut que pour la France : le taux d'une banque centrale étrangère n'en fait pas partie
        self.assertEqual(t.theme_local(it("d", "La banque centrale australienne maintient son taux directeur à 4,85 %")), "")
        self.assertEqual(t.theme_local(it("e", "Le budget de l'Australie : un déficit record")), "")
        self.assertEqual(t.theme_local(it("c", "Le PSG gagne son match")), "Football")
        self.assertEqual(t.theme_local(it("f", "Un nouvel album du chanteur sort vendredi")), "Musique")
        self.assertEqual(t.theme_local(it("g", "Un chien perdu retrouvé à Nantes")), "")

    def test_theme_connu_reutilise_theme_nouveau_cree_avec_explication(self):
        items = [it("a", "x"), it("b", "y"), it("c", "z")]
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")

        def appel(_prompt):
            return {"items": [{"id": "a", "theme": "Budget de la France"},
                              {"id": "b", "theme": "Mouvement lycéen", "explication": "Les blocages et manifestations de lycéens."},
                              {"id": "c", "theme": "aucun"}]}
        bilan = t.attribuer(items, appel, registre=reg, aujourdhui="2026-12-09")
        self.assertEqual(items[0]["theme"], "Budget de la France")
        self.assertEqual((items[1]["theme"], items[1]["theme_origine"]), ("Mouvement lycéen", "modele"))
        self.assertEqual(reg["Mouvement lycéen"], {"explication": "Les blocages et manifestations de lycéens.", "cree": "2026-12-09"})
        self.assertEqual((items[2]["theme"], items[2]["theme_origine"]), ("", "modele"))
        self.assertEqual(bilan["nouveaux"], 1)

    def test_nom_tres_proche_rattache_a_l_existant(self):
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        self.assertEqual(t.rapprocher("budget de la france", reg), "Budget de la France")
        self.assertEqual(t.rapprocher("Budget de la France 2027", reg), "Budget de la France")
        self.assertIsNone(t.rapprocher("Mouvement lycéen", reg))

    def test_nom_invalide_ou_trop_de_creations_repli(self):
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        items = [it("a", "Le budget de l'État français adopté"), it("b", "x")]
        res = {"items": [{"id": "a", "theme": "<script>"}, {"id": "b", "theme": "Un nom beaucoup trop long pour un thème de graphique sur la page"}]}
        t.attribuer(items, lambda p: res, registre=reg)
        self.assertEqual(len(reg), len(t.THEMES))                      # rien d'invalide n'entre au registre
        self.assertEqual(items[0]["theme"], "Budget de la France")        # le repli par mots-clés prend le relais

    def test_creations_plafonnees_par_passage(self):
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        items = [it(f"i{n}", f"x{n}") for n in range(33)]
        mots = ["Volcan", "Tempête", "Élection", "Procès", "Grève", "Tournoi", "Festival", "Séisme", "Naufrage", "Sommet", "Cyberattaque", "Inondation",
                "Référendum", "Pénurie", "Épidémie", "Mission lunaire", "Scandale", "Fusion", "Rachat", "Négociation", "Boycott", "Sécheresse", "Incendie",
                "Récession", "Pandémie", "Attentat", "Coup d'État", "Embargo", "Sanctions", "Migration", "Vaccin", "Satellite", "Tarifs"]
        res = {"items": [{"id": f"i{n}", "theme": f"{mots[n]} en cours", "explication": "e"} for n in range(len(items))]}
        bilan = t.attribuer(items, lambda p: res, registre=reg)
        self.assertEqual(bilan["nouveaux"], t.MAX_NOUVEAUX)

    def test_theme_disparu_du_registre_est_reclasse(self):
        x = it("a", "Le budget de l'État", theme="Santé", origine="modele")           # « Santé » n'est plus un thème du registre
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        t.attribuer([x], lambda p: {"items": [{"id": "a", "theme": "Budget de la France"}]}, registre=reg)
        self.assertEqual(x["theme"], "Budget de la France")

    def test_modele_en_panne_repli_mots_cles(self):
        def appel(_p):
            raise OSError("réseau")
        items = [it("a", "Le budget de l'État français adopté")]
        t.attribuer(items, appel, journal=lambda *_: None)
        self.assertEqual((items[0]["theme"], items[0]["theme_origine"]), ("Budget de la France", "mots-cles"))

    def test_culture_et_sport_sans_theme_sont_revus_une_seule_fois(self):
        a = it("a", "Un album sort", origine="modele")
        a["domaine"], a["theme"] = "culture-divertissement", ""
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        appels = []

        def appel(prompt):
            appels.append(prompt)
            return {"items": [{"id": "a", "theme": "Musique"}]}
        t.attribuer([a], appel, journal=lambda *_: None, registre=reg)
        self.assertEqual((a["theme"], a["theme_v"]), ("Musique", t.VERSION_CLASSEMENT))
        b = it("b", "Un fait divers", origine="modele")
        b["domaine"], b["theme"] = "sport", ""
        t.attribuer([b], lambda p: {"items": [{"id": "b", "theme": "aucun"}]}, journal=lambda *_: None, registre=reg)
        t.attribuer([b], lambda p: appels.append("encore") or {"items": []}, journal=lambda *_: None, registre=reg)
        self.assertEqual(len(appels), 1)        # b, déjà revu en version courante, n'est plus renvoyé au modèle

    def test_theme_leger_sur_un_sujet_deplace_vers_une_rubrique_serieuse_est_revu(self):
        x = it("n", "Propos racistes dans un stade : condamnation", theme="Football", origine="modele")
        x["domaine"], x["theme_v"] = "politique-institutions", 2
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        t.attribuer([x], lambda p: {"items": [{"id": "n", "theme": "aucun"}]}, journal=lambda *_: None, registre=reg)
        self.assertEqual((x["theme"], x["theme_v"]), ("", t.VERSION_CLASSEMENT))
        appels = []
        y = it("m", "Match nul", theme="Football", origine="modele")
        y["domaine"], y["theme_v"] = "sport", 2
        t.attribuer([y], lambda p: appels.append(p) or {"items": []}, journal=lambda *_: None, registre=reg)
        self.assertEqual((y["theme"], appels), ("Football", []))        # un vrai sujet de sport garde son thème, sans nouvel appel

    def test_deja_classe_par_le_modele_pas_reclasse(self):
        x = it("a", "Le budget", theme="Climat et météo", origine="modele")
        t.attribuer([x], lambda p: {"items": []}, registre=t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json"))
        self.assertEqual(x["theme"], "Climat et météo")

    def test_le_prompt_donne_les_themes_connus_et_autorise_les_nouveaux(self):
        reg = t.charger_registre(Path(tempfile.gettempdir()) / "inexistant-themes.json")
        reg["Mouvement lycéen"] = {"explication": "Les lycéens mobilisés.", "cree": "2026-12-09"}
        p = t.prompt_themes([it("a", "x")], reg)
        for lib in reg:
            self.assertIn(lib, p)
        self.assertIn("NOUVEAU thème", p)
        self.assertIn("jamais une rubrique", p)


class HistoriqueTest(unittest.TestCase):
    def test_compte_par_date_d_actualite(self):
        c = t.compter([it("a", "x", "2026-12-08", "Santé"), it("b", "y", "2026-12-08", ""), it("c", "z", "2026-12-09", "Santé")], "2026-12-09")
        self.assertEqual(c["2026-12-08"], {"total": 2, "themes": {"Santé": 1}, "medias": {"Santé": 1}})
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
        return histo({j: (20, {"Budget de la France": budget[i], "Ukraine et Russie": ukr[i], "Santé": sante[i]}) for i, j in enumerate(self.JOURS)})

    def test_hausse_baisse_stable(self):
        h = self.base([1, 1, 1, 6, 8], [6, 6, 5, 1, 1], [3, 3, 3, 3, 3])
        r = t.analyse(h, "2026-12-08")
        tend = {x["libelle"]: x["tendance"] for x in r["themes"]}
        self.assertEqual(tend, {"Budget de la France": "monte", "Ukraine et Russie": "baisse", "Santé": "stable"})

    def test_en_hausse_d_abord_puis_stables_puis_en_baisse(self):
        """Le rang « les plus en hausse » (tri de la page) : en hausse, puis stables, puis en baisse."""
        h = self.base([1, 1, 1, 6, 8], [6, 6, 5, 1, 1], [3, 3, 3, 3, 3])
        lignes = sorted(t.analyse(h, "2026-12-08")["themes"], key=lambda x: x["rang_hausse"])
        self.assertEqual([x["tendance"] for x in lignes], ["monte", "stable", "baisse"])

    def test_les_plus_gros_d_abord_selon_les_medias(self):
        """Un thème moins nombreux mais repris par beaucoup plus de médias passe devant."""
        h = histo({j: (20, {"Gros": 2, "Petit": 4, "Moyen": 3}) for j in self.JOURS})
        for j in self.JOURS:
            h["jours"][j]["medias"] = {"Gros": 14, "Petit": 4, "Moyen": 6}
        r = t.analyse(h, "2026-12-08")
        self.assertTrue(r["poids_ok"])
        self.assertEqual([x["libelle"] for x in r["themes"]], ["Gros", "Moyen", "Petit"])
        self.assertEqual(r["themes"][0]["m"], 70)

    def test_sans_donnee_de_medias_on_garde_le_nombre_d_actualites(self):
        h = histo({j: (20, {"Gros": 2, "Petit": 4, "Moyen": 3}) for j in self.JOURS})
        r = t.analyse(h, "2026-12-08")
        self.assertFalse(r["poids_ok"])
        self.assertEqual(r["themes"][0]["libelle"], "Petit")

    def test_themes_dynamiques_pris_dans_l_historique(self):
        h = histo({j: (20, {"Mouvement lycéen": 3, "Starmind et l'astronomie": 3, "Budget de la France": 3}) for j in self.JOURS})
        self.assertEqual({x["libelle"] for x in t.analyse(h, "2026-12-08")["themes"]}, {"Mouvement lycéen", "Starmind et l'astronomie", "Budget de la France"})

    def test_trop_tot_sans_assez_de_jours(self):
        h = histo({"2026-12-07": (20, {"Budget de la France": 4, "Santé": 4, "Ukraine et Russie": 4}), "2026-12-08": (20, {"Budget de la France": 5, "Santé": 4, "Ukraine et Russie": 4})})
        r = t.analyse(h, "2026-12-08")
        self.assertFalse(r["suffisant"])
        self.assertTrue(all(x["tendance"] == "tot" for x in r["themes"]))

    def test_journee_trop_pauvre_ignoree(self):
        h = self.base([2, 2, 2, 2, 2], [2, 2, 2, 2, 2], [2, 2, 2, 2, 2])
        h["jours"]["2026-12-07"]["total"] = 2
        self.assertNotIn("2026-12-07", t.analyse(h, "2026-12-08")["jours"])

    def test_moins_de_trois_themes_pas_de_bloc(self):
        h = histo({j: (20, {"Budget de la France": 3, "Santé": 3}) for j in self.JOURS})
        self.assertIsNone(t.analyse(h, "2026-12-08"))
        self.assertEqual(t.bloc_html(None, [], lambda x: ""), "")


class PageTest(unittest.TestCase):
    def donnees(self):
        themes_ = ["Budget de la France", "Santé", "Ukraine et Russie", "Budget de la France", "Santé", "Ukraine et Russie", "Budget de la France"]
        items = [it(f"i{n}", f"Sujet numéro {n} sur un thème", "2026-12-08", themes_[n % 7], note=5 - n % 4) for n in range(14)]
        for k, x in enumerate(items):
            x["theme"] = themes_[k % 7]
        return {"genere_le": "2026-12-08", "sources": {}, "jours": {"2026-12-08": items}}

    def test_bloc_dans_la_page_apres_la_liste(self):
        h = a.rendre_contenu(self.donnees())
        self.assertIn('id="themes"', h)
        self.assertGreater(h.index('id="themes"'), h.index('id="le-fil"'))
        self.assertIn("Les thèmes du moment", h)
        self.assertIn('data-theme="budget-de-la-france"', h)           # chaque carte porte son thème
        self.assertIn("De quoi parle-t-on ?", h)

    def test_explication_du_theme_et_ce_qui_le_fait_monter(self):
        jours = ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]
        items = [it(f"i{n}", f"Sujet récent {n}", "2026-12-08", "Budget de la France", note=3) for n in range(3)] + [
            it(f"j{n}", f"Sujet ancien {n}", "2026-12-04", "Budget de la France") for n in range(3)]
        h_ = histo({j: (20, {"Budget de la France": 1 if j < "2026-12-07" else 7, "Climat et météo": 4, "Santé": 4}) for j in jours})
        analyse = t.analyse(h_, "2026-12-08")
        reg = {"Budget de la France": {"explication": "Explication du budget.", "cree": ""}}
        h = t.bloc_html(analyse, items, lambda x: x["titre"], reg)
        self.assertIn("Explication du budget.", h)
        self.assertIn("Ce qui le fait monter", h)
        self.assertIn("Sujet récent", h)
        self.assertNotIn("Sujet ancien", h.split("Ce qui le fait monter")[1].split("</ul>")[0])

    def test_filtre_par_theme_dans_le_script(self):
        h = a.rendre_contenu(self.donnees())
        self.assertIn("th-voir", h)
        self.assertIn("data-theme", h)
        self.assertIn('id="th-actif"', h)
        self.assertIn("searchParams.set('theme', th)", h)

    def test_le_lien_d_un_theme_fonctionne_aussi_pour_les_cinq_plus_importantes(self):
        """Un thème dont toutes les actualités sont dans le haut de page garde son bouton : le filtre couvre les deux blocs,
        sur les mêmes jours que la barre (le nombre du bouton est celui de la barre)."""
        h = a.rendre_contenu(self.donnees())
        self.assertIn('class="th-b" aria-expanded="false" aria-controls="th-d0" data-theme=', h)       # un lien ?theme= retrouve son libellé
        self.assertIn('data-debut="2026-12-08"', h)
        self.assertIn('data-date="2026-12-08"', h)
        self.assertIn("'#a-la-une .nw'", h)
        self.assertNotIn("Ses actualités sont dans les 5 plus importantes", h)

    def test_carte_masquee_par_un_filtre_ne_reste_jamais_affichee(self):
        """Régression : `.nw-liste .nw.avec-photo{display:grid}` l'emportait sur `.nw[hidden]` : le filtre comptait juste mais
        les cartes restaient à l'écran. La règle de masquage doit être prioritaire."""
        self.assertIn("[hidden]{display:none!important}", (Path(a.__file__).resolve().parents[2] / "assets/journal.css").read_text(encoding="utf-8"))

    def test_pas_assez_de_themes_pas_de_bloc(self):
        d = {"genere_le": "2026-12-08", "sources": {}, "jours": {"2026-12-08": [it(f"i{n}", f"Sujet {n}", theme="") for n in range(8)]}}
        self.assertNotIn('id="themes"', a.rendre_contenu(d))

    def test_classer_themes_ne_reclasse_pas_un_meme_sujet_deux_fois(self):
        x = it("a", "Le budget de l'État", "2026-12-08")
        y = {**x, "date": "2026-12-08"}
        d = {"genere_le": "2026-12-09", "sources": {}, "jours": {"2026-12-08": [x], "2026-12-09": [y]}}
        with tempfile.TemporaryDirectory() as tmp:
            from unittest import mock
            with mock.patch.object(t, "HISTORIQUE", Path(tmp) / "t.json"), mock.patch.object(t, "REGISTRE", Path(tmp) / "r.json"):
                a.classer_themes(d, avec_modele=False, ecrire=False)
        self.assertEqual(d["jours"]["2026-12-08"][0]["theme"], d["jours"]["2026-12-09"][0]["theme"])



class AccueilThemesTest(unittest.TestCase):
    def th(self, nom, n, tend=None, m=None):
        return {"slug": nom.lower().replace(" ", "-"), "libelle": nom, "n": n, "m": n if m is None else m, "tendance": tend, "courbe": []}

    def test_lignes_cliquables_vers_la_page_actualite(self):
        an = {"suffisant": True, "jours": ["2026-12-04", "2026-12-09"], "themes": [self.th("Alpha", 9, "hausse"), self.th("Beta", 6), self.th("Gamma", 4), self.th("Delta", 3)]}
        bloc = t.bloc_accueil(an)
        self.assertIn('id="themes-accueil"', bloc)
        self.assertEqual(bloc.count('class="thh-l"'), 4)
        self.assertIn('href="actualite.html?theme=alpha"', bloc)
        self.assertLess(bloc.index("Alpha"), bloc.index("Beta"))

    def test_barre_selon_les_medias_et_double_chiffre(self):
        an = {"suffisant": True, "poids_ok": True, "jours": ["2026-12-04", "2026-12-09"],
              "themes": [self.th("Alpha", 14, m=69), self.th("Beta", 9, m=20), self.th("Gamma", 4, m=8), self.th("Delta", 3, m=3)]}
        bloc = t.bloc_accueil(an)
        self.assertIn("69\u00a0médias", bloc)
        self.assertIn("14\u00a0actualités", bloc)
        self.assertIn('style="width:100%"', bloc)
        self.assertIn("style=\"width:29%\"", bloc)             # 20 / 69 médias

    def test_pas_assez_de_themes_pas_de_bloc(self):
        self.assertEqual(t.bloc_accueil(None), "")
        self.assertEqual(t.bloc_accueil({"jours": ["2026-12-09"], "themes": [self.th("A", 5), self.th("B", 4)]}), "")

    def test_injection_idempotente(self):
        from actualite_diffusion import injecter_themes
        page = '<section class="featured-article" id="dernier-scenario"><p>x</p></section>\n<main>m</main>'
        bloc = "<!-- themes:start -->X<!-- themes:end -->"
        une = injecter_themes(page, bloc)
        self.assertEqual(injecter_themes(une, bloc), une)
        self.assertLess(une.index("</section>"), une.index("themes:start"))

if __name__ == "__main__":
    unittest.main()
