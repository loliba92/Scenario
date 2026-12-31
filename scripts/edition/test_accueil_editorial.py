"""Accueil éditorial (proposition A, 7 décembre 2026) : dernier scénario, duo actualité | signaux, scénarios précédents."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_html as b  # noqa: E402


def carte(kind, pct, titre):
    return (f'<article class="card" data-kind="{kind}"><div class="gauge"><div class="gauge-num">{pct}%</div></div>'
            f'<h3>{titre}</h3><p>…</p></article>')


ARTICLE = {"edition_id": "2026-12-06", "date_str": "2026-12-06", "title": "Une question d'avenir", "image_url": "img/x.webp",
           "domain": next(iter(b.DOMAIN_THEME_SLUGS)), "question": "Que va-t-il se passer ?", "problematique": "Que va-t-il se passer ?",
           "scenarios": [{"kind": "favorable", "pct": 30, "titre": "Accord"}, {"kind": "stable", "pct": 50, "titre": "Statu quo"},
                         {"kind": "degrade", "pct": 20, "titre": "Rupture"}]}


class TestExtraction(unittest.TestCase):
    def test_la_photo_reste_cadree_sur_le_visage(self):
        """30 décembre 2026 : recoupée au milieu, la photo de Teddy Riner avait perdu la tête sur l'accueil."""
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            url = "assets/x/2026-12-30.jpg"
            (Path(d) / "assets/x").mkdir(parents=True)
            self.assertIn("--tel:50% 25%;--ordi:50% 25%", b.photo_du_jour(url, d))           # rien de noté : le haut, jamais le milieu
            self.assertNotIn("<source", b.photo_du_jour(url, d))
            (Path(d) / "assets/x/2026-12-30.json").write_text(json.dumps({"cadrage": {"carre": [46, 13], "large": [57, 18]}}))
            (Path(d) / "assets/x/2026-12-30-wide.jpg").write_bytes(b"x")
            h = b.photo_du_jour(url, d)
            self.assertIn('src="assets/x/2026-12-30-wide.jpg"', b.vignette(url, d))
        self.assertIn('srcset="assets/x/2026-12-30-wide.jpg"', h)
        self.assertIn("--tel:57% 18%;--ordi:46% 13%", h)

    def test_trois_scenarios(self):
        page = carte("favorable", 25, "Un <em>accord</em> &amp; une suite") + carte("stable", 45, "Statu quo") + carte("degrade", 30, "Crise")
        sc = b.extract_scenarios(page)
        self.assertEqual([s["kind"] for s in sc], ["favorable", "stable", "degrade"])
        self.assertEqual(sc[0], {"kind": "favorable", "pct": 25, "titre": "Un accord & une suite"})

    def test_incomplet_ou_vide(self):
        self.assertEqual(b.extract_scenarios(carte("favorable", 25, "A") + carte("stable", 45, "B")), [])
        self.assertEqual(b.extract_scenarios(""), [])
        self.assertEqual(b.extract_scenarios(None), [])


class TestBlocs(unittest.TestCase):
    def test_dernier_scenario(self):
        h = b.build_dernier_scenario(ARTICLE, theme_link_base="themes/")
        self.assertIn('<section class="featured-article" id="dernier-scenario">', h)
        self.assertNotIn("eventail", h)            # pas de réponse chiffrée : la question seule
        self.assertIn('Que <span style="white-space:nowrap">va-t-il</span> se passer&nbsp;?', h)
        self.assertNotIn("Favorable", h)
        self.assertIn('href="archives/2026-12-06.html"', h)
        self.assertIn("Lire le scénario", h)
        self.assertIn('href="https://open.spotify.com/show/1eycE00I2egdNO50oqeDFQ"', h)
        self.assertIn("Écouter sur Spotify", h)

    def test_un_mot_a_traits_d_union_ne_se_coupe_pas(self):
        self.assertEqual(b.mots_entiers("le Sahel s'embrase-t-il ?"), 'le Sahel <span style="white-space:nowrap">s\'embrase-t-il</span> ?')
        self.assertIn('nowrap">au-dessus</span> de', b.mots_entiers("repasser au-dessus de 2 euros"))
        self.assertEqual(b.mots_entiers("Bab el-Mandeb"), "Bab el-Mandeb")

    def test_dernier_scenario_avec_reponse(self):
        h = b.build_dernier_scenario(dict(ARTICLE, reponse=b.extract_reponse(b._reponse_html({"reponse": {"mot": "non", "pct": 75}}))))
        self.assertIn('aria-label="Notre réponse\u00a0: non, à 75\u00a0%"', h)
        self.assertIn("oui 25\u00a0%", h)

    def test_eventail_un_trait_pour_cinq_pour_cent(self):
        for mot, pct, attendu in (("non", 75, 15), ("oui", 50, 10), ("oui", 63, 13), ("non", 100, 19), ("oui", 0, 1)):
            h = b.eventail({"mot": mot, "pct": pct})
            self.assertEqual((h.count("<path"), h.count('<path class="ev-r"')), (20, attendu))

    def test_reponse_relue_dans_une_edition_journal(self):
        """L'édition en présentation « journal » garde sa réponse sur l'accueil (28 décembre 2026 : le dessin disparaissait)."""
        import build_html
        page = '<p>Notre réponse&nbsp;: non</p><svg class="eventail" aria-label="Notre réponse\u00a0: non, à 75\u00a0%">'
        self.assertEqual(build_html.extract_reponse(page), {"mot": "non", "pct": 75})
        self.assertIsNone(build_html.extract_reponse("<p>Sans réponse</p>"))

    def test_ancienne_edition_sans_reponse(self):
        self.assertIsNone(b.extract_reponse("<p>ancienne édition</p>"))

    def test_dernier_scenario_sans_question(self):
        a = dict(ARTICLE, problematique=None)
        h = b.build_dernier_scenario(a)
        self.assertNotIn("hs-sc", h)
        self.assertNotIn("hs-q", h)

    def test_la_question_courte_devient_le_grand_titre(self):
        q = "La loi parviendra-t-elle à tout changer d'ici 2027 ?"
        a = dict(ARTICLE, problematique=q, reponse={"mot": "non", "pct": 75}, courte={"question": "La loi peut-elle tout changer ?", "echeance": "D'ici 2027", "origine": q})
        h = b.build_dernier_scenario(a)
        titre = h[h.index("hs-titre"):h.index("</h2>")]
        self.assertIn("tout changer", titre)
        self.assertIn("hs-ech", h)
        for autre in (dict(a, reponse=None), dict(a, courte=dict(a["courte"], origine="Une autre question ?")), dict(a, courte=None)):
            self.assertNotIn("hs-ech", b.build_dernier_scenario(autre))         # sans réponse, ou question changée depuis : le titre reste

    def test_question_courte_controlee(self):
        import question_accueil as qa
        q = "La nouvelle loi parviendra-t-elle à priver la Chine de puces d'ici fin 2027 ?"
        bon = {"question": "Les États-Unis peuvent-ils priver la Chine de puces ?", "echeance": "D'ici à la fin de 2027"}
        self.assertEqual(qa.defaut(bon, q), "")
        for mauvais in (None, dict(bon, echeance=""), dict(bon, echeance="D'ici 2028"), dict(bon, question="Trop court ?"), dict(bon, question="Une loi contre la Chine")):
            self.assertTrue(qa.defaut(mauvais, q))
        self.assertEqual(qa.raccourcir(q, lambda p, m: {"fidele": True} if "Grand titre, avec" in p else bon), bon)
        self.assertIsNone(qa.raccourcir(q, lambda p, m: {"fidele": False} if "Grand titre, avec" in p else bon))

    def test_duo_garde_les_reperes(self):
        h = b.build_duo("", "")
        for repere in ("<!-- actualite:start -->", "<!-- actualite:end -->", "<!-- a-venir:start -->", "<!-- a-venir:end -->"):
            self.assertIn(repere, h)
        self.assertLess(h.index("actualite:start"), h.index("a-venir:start"))
        duo = b.build_duo("ACTU", "SIG", "METEO")
        self.assertLess(duo.index("ACTU"), duo.index("METEO"))
        self.assertEqual(duo.count("home-jeux"), 1)

    def test_precedents(self):
        self.assertEqual(b.build_precedents([]), "")
        h = b.build_precedents([ARTICLE] * 4)
        self.assertEqual(h.count("<li>"), 4)
        self.assertIn('id="dernieres-editions"', h)
        self.assertIn('href="archives.html"', h)

    def test_tete_journal(self):
        h = b.tete_journal("../")
        self.assertRegex(h, r'href="\.\./assets/journal\.css\?v=[0-9a-f]{8}"')
        for schema in ("light", "dark"):
            self.assertIn(f"(prefers-color-scheme: {schema})", h)


class TestScenariosDuJour(unittest.TestCase):
    """Lecture des trois scénarios dans le contenu généré le matin (generate_post_edition.py)."""
    CONTENU = {"cards": {"favorable": {"pct": "35%", "h3": "Un <b>accord</b> &amp; après"},
                         "stable": {"pct": 45, "h3": "Statu quo"},
                         "degrade": {"pct": " 20 % ", "h3": "Rupture"}}}

    def test_lecture(self):
        sc = b.scenarios_du_contenu(self.CONTENU)
        self.assertEqual([(s["kind"], s["pct"]) for s in sc], [("favorable", 35), ("stable", 45), ("degrade", 20)])
        self.assertEqual(sc[0]["titre"], "Un accord & après")

    def test_jamais_bloquant(self):
        for mauvais in ({}, None, {"cards": {}}, {"cards": {"favorable": {"pct": "x", "h3": "A"}}}):
            self.assertEqual(b.scenarios_du_contenu(mauvais), [])

    def test_valeurs_invalides(self):
        trop = {"cards": dict(self.CONTENU["cards"], stable={"pct": 140, "h3": "Statu quo"})}
        sans_titre = {"cards": dict(self.CONTENU["cards"], degrade={"pct": 20, "h3": "<i> </i>"})}
        self.assertEqual(b.scenarios_du_contenu(trop), [])
        self.assertEqual(b.scenarios_du_contenu(sans_titre), [])


class TestDetailsDesBlocs(unittest.TestCase):
    def test_image_decorative_et_lien_unique_au_clavier(self):
        h = b.build_dernier_scenario(ARTICLE)
        self.assertIn('class="hs-img" href="archives/2026-12-06.html" tabindex="-1" aria-hidden="true"', h)
        self.assertIn('fetchpriority="high"', h)

    def test_lien_vers_edition_par_identifiant(self):
        a = dict(ARTICLE, edition_id="2026-12-06-espagne")
        self.assertIn('href="archives/2026-12-06-espagne.html"', b.build_dernier_scenario(a))
        self.assertIn('href="archives/2026-12-06-espagne.html"', b.build_precedents([a]))
        sans_id = {k: v for k, v in ARTICLE.items() if k != "edition_id"}
        self.assertIn('href="archives/2026-12-06.html"', b.build_precedents([sans_id]))

    def test_precedents_sans_domaine(self):
        h = b.build_precedents([dict(ARTICLE, domain="")])
        self.assertNotIn(" · ", h.split('class="hp-m">')[1].split("</span>")[0])
        self.assertIn('loading="lazy"', h)


class TestAccueilAssemble(unittest.TestCase):
    """La vraie page d'accueil, assemblée à partir de index.html et des archives du dépôt."""
    @classmethod
    def setUpClass(cls):
        racine = Path(b.__file__).resolve().parents[2]
        shell = b.extract_shell((racine / "index.html").read_text(encoding="utf-8"))
        cls.page = b.assemble_home_page(shell, "2026-12-07", 137, racine, today_entry=dict(ARTICLE, date_str="2026-12-07", edition_id="2026-12-07"),
                                        theme_link_base="themes/")

    def test_ordre_des_sections(self):
        p = self.page
        positions = [p.index(x) for x in ('id="dernier-scenario"', 'class="home-duo"', 'class="ach-liste"', 'id="themes-accueil"', 'class="home-jeux"', 'id="dernieres-editions"', 'id="matieres"')]
        self.assertEqual(positions, sorted(positions))

    def test_actualite_avant_signaux_dans_le_duo(self):
        duo = self.page[self.page.index('class="home-duo"'):self.page.index('id="dernieres-editions"')]
        self.assertLess(duo.index("<!-- actualite:start -->"), duo.index("<!-- a-venir:start -->"))

    def test_un_seul_bloc_de_chaque(self):
        p = self.page
        for unique in ('id="dernier-scenario"', 'class="home-duo"', 'id="dernieres-editions"', '<template id="gabarit-editions">', "assets/journal.css",
                       "<!-- actualite:start -->", "<!-- a-venir:start -->"):
            self.assertEqual(p.count(unique), 1, unique)

    def test_quatre_precedents_sans_l_edition_du_jour(self):
        prec = self.page[self.page.index('id="dernieres-editions"'):]
        prec = prec[:prec.index("</section>")]
        self.assertEqual(prec.count("<li>"), 4)
        self.assertNotIn("archives/2026-12-07.html", prec)

    def test_rembobine_et_quiz_avec_l_actualite(self):
        self.assertIn("actualite.html?rembobine=1", b.jeux())
        self.assertIn("quiz.html", b.jeux())

    def test_le_gabarit_des_editions_survit_a_l_accueil(self):
        """L'accueil sert de gabarit aux éditions suivantes : reconstruit deux fois, il rend exactement les mêmes morceaux."""
        un = b.extract_shell(self.page)
        racine = Path(b.__file__).resolve().parents[2]
        deux = b.extract_shell(b.assemble_home_page(un, "2026-12-07", 137, racine, theme_link_base="themes/"))
        self.assertEqual({k: v for k, v in un.items()}, {k: v for k, v in deux.items()})
        self.assertIn("--ink", un["style_block"])
        self.assertIn("fonts.googleapis.com", un["head_static"])
        self.assertNotIn("journal.css", un["head_static"] + un["style_block"])

    def test_problematique_courte(self):
        q = lambda t: b.extract_problematique(f'<p class="question-text">{t}</p>')
        self.assertEqual(q("Le foot peut-il survivre ?"), "Le foot peut-il survivre ?")
        self.assertEqual(q("L'Assemblée générale de l'ONU validera-t-elle la nomination de Catherine Pollard comme secrétaire générale par intérim, "
                           "et un successeur permanent sera-t-il trouvé ?"),
                         "L'Assemblée générale de l'ONU validera-t-elle la nomination de Catherine Pollard comme secrétaire générale par intérim ?")
        self.assertEqual(q("Après l'abandon du droit de veto des maires et l'assouplissement sur les passoires, la nouvelle loi peut-elle relancer "
                           "l'offre locative sans aggraver la crise ?"),
                         "La nouvelle loi peut-elle relancer l'offre locative sans aggraver la crise ?")
        self.assertEqual(q("Le rejet par Donald Trump de toute régulation mondiale de l'IA au G20 de Miami peut-il conduire à une fragmentation "
                           "entre États-Unis, Chine et Europe d'ici 2028 ?"),
                         "Le rejet par Donald Trump de toute régulation mondiale de l'IA au G20 de Miami peut-il conduire à une fragmentation "
                         "entre États-Unis, Chine et Europe ?", "jamais coupée au milieu d'une énumération")
        self.assertIsNone(b.extract_problematique(""))
        self.assertEqual(q("Le budget sera-t-il voté&nbsp;?"), "Le budget sera-t-il voté ?")

    def test_style_present(self):
        self.assertIn("<style", self.page)
        self.assertIn("</style>", self.page)


class LaVideo(unittest.TestCase):
    def test_une_video_trop_ancienne_disparait(self):
        import datetime as dt, tempfile
        from pathlib import Path
        from unittest import mock
        import build_html as bh
        f = Path(tempfile.mkdtemp()) / "video.json"
        f.write_text('{"jour": "2026-12-30", "duree": 36, "credits": ""}', encoding="utf-8")
        for jour, vue in (("2026-12-30", True), ("2027-01-02", True), ("2027-01-03", False)):
            with mock.patch.object(bh, "VIDEO", f), mock.patch.object(bh.dates_texte, "aujourdhui", return_value=dt.date.fromisoformat(jour)):
                self.assertEqual("jeu-video" in bh.jeux(), vue, jour)


if __name__ == "__main__":
    unittest.main()
