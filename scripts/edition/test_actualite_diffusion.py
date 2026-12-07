import datetime as dt
import sys
import unittest
import xml.dom.minidom
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite_diffusion as d  # noqa: E402


def item(id_, note, domaine="international", en_clair="Un résumé qui donne le contexte de l'actualité du jour.", **extra):
    return {"id": id_, "titre": f"Titre {id_}", "titre_fr": f"Titre {id_} & suite", "domaine": domaine, "score": 10, "note": note,
            "medias": [], "liens": [], "date": "2026-12-07", "recent": "2026-12-07T05:00:00Z", "en_clair": en_clair,
            "couverture": {"etat": "non", "raison": "fait"}, **extra}


def donnees(*items):
    return {"genere_le": "2026-12-07", "jours": {"2026-12-07": list(items)}}


INDEX = '<style>a{}</style><section class="featured-article"><p>x</p></section>\n<!-- a-venir:start -->A<!-- a-venir:end -->\n<main>m</main>'


class AccueilTest(unittest.TestCase):
    def test_cinq_actualites_les_plus_importantes_avec_resume(self):
        bloc = d.bloc_accueil(donnees(item("a", 1), item("b", 5, "politique-institutions"), item("c", 4, "sport"), item("e", 3, "economie-entreprises"),
                                      item("f", 3, "culture-divertissement"), item("g", 2, "tech-numerique")))
        self.assertEqual(bloc.count("<li>"), 5)
        for attendu in ("n-b", "n-c", "n-e", "n-f", "n-g", "ach-resume", "Tout voir", "les 5 plus importantes", "<ol"):
            self.assertIn(attendu, bloc)
        self.assertNotIn("n-a", bloc)
        self.assertLess(bloc.index("n-b"), bloc.index("n-c"))

    def test_jamais_de_pas_de_scenario_sur_l_accueil(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        self.assertNotIn("Pas de scénario", bloc)
        self.assertNotIn("Pas sur Scénario", bloc)
        self.assertNotIn("ach-sc", bloc)

    def test_marque_scenario_prevu_ou_publie(self):
        pre = item("a", 5, couverture={"etat": "prevu", "date": "2026-12-09", "titre": "x"})
        pub = item("b", 4, "sport", couverture={"etat": "traite", "date": "2026-12-03", "titre": "y"})
        bloc = d.bloc_accueil(donnees(pre, pub, item("c", 3, "economie-entreprises")))
        self.assertIn("Scénario prévu le 9 décembre", bloc)
        self.assertIn("Scénario publié", bloc)

    def test_pas_assez_de_matiere_pas_de_bloc(self):
        self.assertEqual(d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"))), "")
        self.assertEqual(d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, en_clair=""))), "")

    def test_rubriques_variees_d_abord(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 5), item("c", 4, "sport"), item("e", 3, "economie-entreprises"),
                                      item("f", 2, "culture-divertissement"), item("g", 1, "tech-numerique")))
        self.assertIn("n-a", bloc)
        self.assertIn("n-g", bloc)          # une rubrique différente passe avant le second sujet international
        self.assertNotIn("n-b", bloc)

    def test_injection_apres_a_venir_et_idempotente(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        une = d.injecter(INDEX, bloc)
        self.assertLess(une.index("<!-- a-venir:end -->"), une.index("<!-- actualite:start -->"))
        self.assertEqual(d.injecter(une, bloc), une)
        self.assertEqual(d.injecter(une, "").count("<li>"), 0)          # vidé, mais les repères restent en place
        self.assertEqual(d.injecter(une, "").count("actualite:start"), 1)

    def test_remplace_sur_place_dans_le_duo(self):
        duo = '<style>a{}</style><section class="home-duo"><div class="home-duo-col">\n' + d.START + "\nvieux\n" + d.END + '\n</div></section>'
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        une = d.injecter(duo, bloc)
        self.assertNotIn("vieux", une)
        self.assertIn('<div class="home-duo-col">\n' + d.START, une)
        self.assertTrue(une.endswith(d.END + '\n</div></section>'))
        self.assertEqual(d.injecter(une, bloc), une)

    def test_insertion_apres_le_dernier_scenario_sans_a_venir(self):
        page = '<section class="featured-article" id="dernier-scenario"><p>x</p></section>\n<main>m</main>'
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        une = d.injecter(page, bloc)
        self.assertLess(une.index("</section>"), une.index(d.START))
        self.assertLess(une.index(d.END), une.index("<main>"))

    def test_sans_point_d_ancrage_rien_ne_change(self):
        self.assertEqual(d.injecter("<main>m</main>", "<!-- actualite:start -->x<!-- actualite:end -->"), "<main>m</main>")

    def test_entete_titre_et_tout_voir(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        self.assertIn('id="actualite-accueil"', bloc)
        self.assertIn('aria-labelledby="t-ac"', bloc)
        self.assertIn("les 3 plus importantes", bloc)
        self.assertEqual(bloc.count("Tout voir"), 1)

    def test_jamais_plus_de_cinq(self):
        dom = ["international", "sport", "economie-entreprises", "culture-divertissement", "tech-numerique", "politique-institutions"]
        bloc = d.bloc_accueil(donnees(*[item(f"x{i}", 5 - i % 5, dom[i % 6]) for i in range(12)]))
        self.assertEqual(bloc.count("<li>"), 5)

    def test_la_une_passe_en_premier(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 2, "sport", une=True), item("c", 4, "economie-entreprises")))
        self.assertLess(bloc.index("n-b"), bloc.index("n-a"))

    def test_css_injecte_une_seule_fois(self):
        une = d.injecter_css(INDEX)
        self.assertEqual(d.injecter_css(une), une)
        self.assertEqual(une.count(d.CSS_START), 1)


class FluxTest(unittest.TestCase):
    def test_une_entree_par_jour_la_plus_importante(self):
        base = donnees(item("a", 2), item("b", 5))
        base["jours"]["2026-12-06"] = [item("z", 3)]
        xml_ = d.rendre_flux(base)
        xml.dom.minidom.parseString(xml_)
        self.assertEqual(xml_.count("<item>"), 2)
        self.assertIn("actualite.html#n-b", xml_)
        self.assertNotIn("#n-a<", xml_)
        self.assertIn("actualite-b", xml_)

    def test_texte_echappe_et_resume_present(self):
        xml_ = d.rendre_flux(donnees(item("a", 5)))
        self.assertIn("Titre a &amp; suite", xml_)
        self.assertIn("contexte de l'actualité du jour", xml_)

    def test_jour_sans_resume_pas_d_entree(self):
        self.assertEqual(d.rendre_flux(donnees(item("a", 5, en_clair=""))).count("<item>"), 0)

    def test_scenario_publie_donne_le_lien_de_l_edition(self):
        xml_ = d.rendre_flux(donnees(item("a", 5, couverture={"etat": "traite", "date": "2026-12-03", "titre": "y"})))
        self.assertIn("archives/2026-12-03.html", xml_)

    def test_edition_de_plus_de_30_jours_pas_de_lien(self):
        xml_ = d.rendre_flux(donnees(item("a", 5, couverture={"etat": "traite", "date": "2026-08-30", "titre": "y"})))
        self.assertNotIn("archives/", xml_)

    def test_date_rfc822(self):
        self.assertEqual(d.date_rfc822("2026-12-07"), "Mon, 07 Dec 2026 07:00:00 +0100")


if __name__ == "__main__":
    unittest.main()


class PictoTest(unittest.TestCase):
    def test_picto_devant_la_matiere_sur_l_accueil(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        self.assertEqual(bloc.count('class="dm-ic"'), 3)
        self.assertIn('aria-hidden="true" focusable="false">', bloc)
        self.assertRegex(bloc, r'<span class="ach-tag"><svg class="dm-ic"[^>]*>.*?</svg>International</span>')

    def test_picto_de_chaque_matiere_et_de_repli(self):
        from build_html import MATIERE_ICONS
        for slug, chemins in MATIERE_ICONS.items():
            self.assertIn(chemins, d.a.picto(slug))
        self.assertIn(d.a.PICTO_AUTRE, d.a.picto("autre"))
        self.assertIn(d.a.PICTO_AUTRE, d.a.picto("inconnu"))

    def test_picto_sur_les_cartes_de_la_page(self):
        h = d.a.carte(item("z", 3, "sport"), dt.date(2026, 12, 7))
        self.assertRegex(h, r'<span class="nw-tag"><svg class="dm-ic"[^>]*>.*?</svg>Sport</span>')


class ImportanceTest(unittest.TestCase):
    J = dt.date(2026, 12, 7)

    def test_niveaux(self):
        n = d.a.niveau_importance
        self.assertEqual(n({"note": 5}), 3)
        self.assertEqual(n({"note": 4}), 2)
        self.assertEqual(n({"note": 2, "score": 95}), 1)          # la note de la veille prime sur la reprise par la presse
        self.assertEqual(n({"note": 0, "score": 90}), 3)          # sans note (ancien format) : la reprise par la presse
        self.assertEqual(n({"note": 0, "score": 60, "importance": "haute"}), 2)
        self.assertEqual(n({"une": True, "note": 1}), 3)
        self.assertEqual(n({}), 1)

    def test_carte_icone_et_libelle(self):
        h = d.a.carte(item("z", 5, "sport"), self.J)
        self.assertIn('data-imp="3"', h)
        self.assertIn('<span class="visually-hidden">Importance : </span>Majeur</span>', h)
        self.assertEqual(h.count('class="vide"'), 0)
        h1 = d.a.carte(item("y", 1, "sport"), self.J)
        self.assertIn("Courant", h1)
        self.assertEqual(h1.count('class="vide"'), 2)

    def test_filtre_importance_et_compteurs(self):
        don = {"genere_le": "2026-12-07", "jours": {"2026-12-07": [item("a", 5), item("b", 4, "sport"), item("c", 2, "sport"), item("e", 1)]}}
        page = d.a.rendre_contenu(don)
        self.assertIn('role="group" aria-labelledby="t-imp"', page)
        self.assertRegex(page, r'data-imp="1" aria-pressed="true">Toutes<span class="n">4</span>')
        self.assertRegex(page, r'data-imp="2" aria-pressed="false">Importantes<span class="n">2</span>')
        self.assertRegex(page, r'data-imp="3" aria-pressed="false">Majeures<span class="n">1</span>')
        self.assertIn("importance", d.a.JS_FILTRE)
        self.assertIn("Aucune actualité pour ce filtre.", page)
