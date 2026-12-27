import datetime as dt
import sys
import unittest
import xml.dom.minidom
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite_diffusion as d  # noqa: E402


def item(id_, note, domaine="international", en_clair="Un résumé qui donne le contexte de l'actualité du jour.", **extra):
    return {"id": id_, "titre": f"Titre {id_}", "titre_fr": f"Titre {id_} & suite", "domaine": domaine, "score": 10, "note": note,
            "medias": [], "liens": [{"source": "Le Monde", "url": f"https://www.lemonde.fr/{id_}.html", "titre": f"Titre {id_}"}], "date": "2026-12-07", "recent": "2026-12-07T05:00:00Z", "en_clair": en_clair,
            "couverture": {"etat": "non", "raison": "fait"}, **extra}


def donnees(*items):
    return {"genere_le": "2026-12-07", "jours": {"2026-12-07": list(items)}}


INDEX = '<style>a{}</style><section class="featured-article"><p>x</p></section>\n<!-- a-venir:start -->A<!-- a-venir:end -->\n<main>m</main>'


class AccueilTest(unittest.TestCase):
    def test_trois_actualites_les_plus_importantes_avec_resume(self):
        bloc = d.bloc_accueil(donnees(item("a", 1), item("b", 5, "politique-institutions"), item("c", 4, "sport"), item("e", 3, "economie-entreprises"),
                                      item("f", 3, "culture-divertissement"), item("g", 2, "tech-numerique")))
        self.assertEqual(bloc.count("<li>"), 3)
        for attendu in ("n-b", "n-c", "n-e", "ach-resume", "Toute l’actualité →", "les 3 du jour", "<ol"):
            self.assertIn(attendu, bloc)
        for absent in ("n-a", "n-f", "n-g"):
            self.assertNotIn(absent, bloc)
        self.assertLess(bloc.index("n-b"), bloc.index("n-c"))

    def test_jamais_de_pas_de_scenario_sur_l_accueil(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        self.assertNotIn("Pas de scénario", bloc)
        self.assertNotIn("Pas sur Scénario", bloc)
        self.assertNotIn("ach-sc", bloc)

    def test_marque_scenario_prevu_ou_publie(self):
        pre = item("a", 5, couverture={"etat": "prevu", "date": "2026-12-09", "titre": "x"})
        pub = item("b", 4, "sport", liens=[], couverture={"etat": "traite", "date": "2026-12-05", "titre": "y"})
        bloc = d.bloc_accueil(donnees(pre, pub, item("c", 3, "economie-entreprises")))
        self.assertIn("Scénario en préparation", bloc)
        self.assertNotIn("9 décembre", bloc)              # jamais de date promise
        self.assertIn("Scénario publié", bloc)

    def test_pas_assez_de_matiere_pas_de_bloc(self):
        self.assertEqual(d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"))), "")
        self.assertEqual(d.bloc_accueil(donnees(item("a", 5), item("b", 4, "sport"), item("c", 3, en_clair=""))), "")

    def test_l_accueil_reprend_les_trois_premieres_de_la_page_dans_le_meme_ordre(self):
        """Avant : l'accueil limitait à 2 par rubrique, la page à 3 ; la 3e actualité de la page (12 décembre) manquait à l'accueil."""
        donnees_ = donnees(item("a", 5), item("b", 5), item("x", 5), item("c", 4, "sport"), item("e", 3, "economie-entreprises"),
                           item("f", 2, "culture-divertissement"), item("g", 1, "tech-numerique"))
        page = [it["id"] for it in d.a.semaine_affichee(donnees_)[0]]
        bloc = d.bloc_accueil(donnees_)
        import re
        self.assertEqual(re.findall(r'#n-([\w-]+)"', bloc), page[:3])
        self.assertEqual({"a", "b", "x"}, set(page[:3]))        # trois de la même rubrique : la page les montre, l'accueil aussi

    def test_alignement_dans_tous_les_cas(self):
        """Quelles que soient les données (rubriques, notes, « Une », jours), l'accueil = les trois premières de la page."""
        import random
        import re
        doms = ["international", "sport", "economie-entreprises", "culture-divertissement", "sciences-environnement", "politique-institutions"]
        hasard = random.Random(12)
        for essai in range(60):
            items = [item(f"i{n}", hasard.randint(1, 5), hasard.choice(doms[:hasard.randint(1, 6)]),
                          recent=f"2026-12-0{hasard.randint(6, 7)}T{hasard.randint(10, 23)}:00:00Z", une=(hasard.random() < 0.1))
                     for n in range(hasard.randint(3, 25))]
            donnees_ = donnees(*items)
            page = [it["id"] for it in d.a.semaine_affichee(donnees_)[0]]
            bloc = d.bloc_accueil(donnees_)
            if bloc:
                self.assertEqual(re.findall(r'#n-([\w-]+)"', bloc), page[:3], f"essai {essai}")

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
        self.assertIn("les 3 du jour", bloc)
        self.assertEqual(bloc.count("Toute l’actualité →"), 1)

    def test_jamais_plus_de_trois(self):
        dom = ["international", "sport", "economie-entreprises", "culture-divertissement", "tech-numerique", "politique-institutions"]
        bloc = d.bloc_accueil(donnees(*[item(f"x{i}", 5 - i % 5, dom[i % 6]) for i in range(12)]))
        self.assertEqual(bloc.count("<li>"), 3)

    def test_la_une_passe_en_premier(self):
        bloc = d.bloc_accueil(donnees(item("a", 5), item("b", 2, "sport", une=True), item("c", 4, "economie-entreprises")))
        self.assertLess(bloc.index("n-b"), bloc.index("n-a"))

    def test_css_injecte_une_seule_fois(self):
        une = d.injecter_css(INDEX)
        self.assertEqual(d.injecter_css(une), une)
        self.assertEqual(une.count(d.CSS_START), 1)


class AccueilVisibleSurLaPageTest(unittest.TestCase):
    def test_la_page_montre_les_memes_trois_que_l_accueil(self):
        """Les trois actualités de l'accueil existent sur la page actualité, une seule fois chacune (les liens #n-… y arrivent)."""
        doms = ["sport", "international", "economie-entreprises", "culture-divertissement", "tech-numerique", "autre"]
        autres = [item(f"i{n}", 1 + n % 3, doms[n % 6], recent=f"2026-12-07T{10 + n:02d}:00:00Z") for n in range(12)]
        vedette = item("vedette", 1, "culture-divertissement", recent="2026-12-07T01:00:00Z", une=True)
        donnees_ = donnees(*autres, vedette)
        bloc = d.bloc_accueil(donnees_)
        self.assertIn("n-vedette", bloc)
        page = d.a.rendre_page(donnees_)
        import re
        sur_accueil = re.findall(r'#n-([\w-]+)"', bloc)
        self.assertEqual(len(set(sur_accueil)), 3)
        for i in sur_accueil:
            self.assertEqual(page.count(f'id="n-{i}"'), 1)          # présente, jamais répétée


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
        xml_ = d.rendre_flux(donnees(item("a", 5, liens=[], couverture={"etat": "traite", "date": "2026-12-05", "titre": "y"})))
        self.assertIn("archives/2026-12-05.html", xml_)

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
        self.assertEqual(bloc.count('class="dm-ic"'), 6)        # une fois devant la matière, une fois dans le visuel de repli
        self.assertIn('aria-hidden="true" focusable="false">', bloc)
        self.assertRegex(bloc, r'<span class="ach-tag"><svg class="dm-ic"[^>]*>.*?</svg>Monde</span>')

    def test_picto_de_chaque_matiere_et_de_repli(self):
        from build_html import MATIERE_ICONS
        for slug, chemins in MATIERE_ICONS.items():
            self.assertIn(chemins, d.a.picto(slug))
        self.assertIn(d.a.PICTO_AUTRE, d.a.picto("autre"))
        self.assertIn(d.a.PICTO_AUTRE, d.a.picto("inconnu"))

    def test_picto_sur_les_cartes_de_la_page(self):
        h = d.a.carte(item("z", 3, "sport"), dt.date(2026, 12, 7))
        self.assertRegex(h, r'<span class="nw-tag"><svg class="dm-ic"[^>]*>.*?</svg>Monde · Sport</span>')


class ImportanceTest(unittest.TestCase):
    J = dt.date(2026, 12, 7)

    def test_niveaux(self):
        n = d.a.niveau_importance
        self.assertEqual(n({"note": 5}), 3)
        self.assertEqual(n({"note": 4}), 2)
        self.assertEqual(n({"note": 3}), 2)                       # « notable » s'affiche Important
        self.assertEqual(n({"note": 2}), 1)
        self.assertEqual(n({"note": 2, "score": 95}), 1)          # la note de la veille prime sur la reprise par la presse
        self.assertEqual(n({"note": 0, "score": 90}), 3)          # sans note (ancien format) : la reprise par la presse
        self.assertEqual(n({"note": 0, "score": 60, "importance": "haute"}), 2)
        self.assertEqual(n({"une": True, "note": 1}), 3)
        self.assertEqual(n({}), 1)

    def test_note_basse_l_emporte_sur_l_etiquette_haute(self):
        n = d.a.niveau_importance
        # Loto du 12 décembre : note 1 du modèle, mais score de reprise 81,7 donc « haute » en interne : reste Courant
        self.assertEqual(n({"note": 1, "score": 81.7, "importance": "haute", "couverture": {"etat": "non"}}), 1)
        self.assertEqual(n({"note": 2, "score": 90, "importance": "haute"}), 1)
        # lié à un scénario publié ou en préparation : l'étiquette haute compte encore
        self.assertEqual(n({"note": 1, "importance": "haute", "couverture": {"etat": "prevu"}, "liens": [{"u": 1}]}), 2)

    def test_carte_icone_et_libelle(self):
        h = d.a.carte(item("z", 5, "sport"), self.J)
        self.assertIn('data-imp="3"', h)
        self.assertIn('<span class="visually-hidden">Importance : </span>Majeur</span>', h)
        self.assertEqual(h.count('class="vide"'), 0)
        h1 = d.a.carte(item("y", 1, "sport"), self.J)
        self.assertIn("Courant", h1)
        self.assertEqual(h1.count('class="vide"'), 2)

    def test_filtre_importance_et_compteurs(self):
        haut = [item(f"t{n}", 5, ["sport", "international", "economie-entreprises", "autre", "tech-numerique"][n]) for n in range(5)]
        vieux = lambda *a_, **k: {**item(*a_, **k), "date": "2026-12-04", "recent": "2026-12-04T05:00:00Z"}
        don = {"genere_le": "2026-12-07", "jours": {"2026-12-07": haut + [vieux("a", 5), vieux("b", 4, "sport"), vieux("c", 2, "sport"), vieux("e", 1)]}}
        page = d.a.rendre_contenu(don)
        self.assertIn('role="group" aria-labelledby="t-imp"', page)
        # la liste des 7 jours compte tout : les 5 du jour et les 4 plus anciennes
        self.assertRegex(page, r'data-imp="1" aria-pressed="true">Toutes<span class="n">9</span>')
        self.assertRegex(page, r'data-imp="2" aria-pressed="false">Importantes<span class="n">7</span>')
        self.assertRegex(page, r'data-imp="3" aria-pressed="false">Majeures<span class="n">6</span>')
        self.assertIn("importance", d.a.JS_FILTRE)
        self.assertIn("Aucune actualité pour ce filtre.", page)
        ancien = {**don, "genere_le": "2026-12-14"}                 # le 4 décembre sort de la semaine glissante : rien ne reste
        self.assertNotIn('data-id="a"', d.a.rendre_contenu(ancien))


class PhotoTest(unittest.TestCase):
    J = dt.date(2026, 12, 7)

    def test_flux_media_content_thumbnail_enclosure(self):
        import veille_flux as vf
        xml = b'''<rss xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>A</title><link>https://x/a</link><media:content url="https://img/a.jpg" medium="image"/></item>
<item><title>B</title><link>https://x/b</link><media:group><media:thumbnail url="https://img/b.jpg"/></media:group></item>
<item><title>C</title><link>https://x/c</link><enclosure url="https://img/c.jpg" type="image/jpeg" length="0"/></item>
<item><title>D</title><link>https://x/d</link><enclosure url="https://x/d.mp3" type="audio/mpeg" length="0"/></item>
</channel></rss>'''
        imgs = [a["image"] for a in vf.parser_flux(xml)]
        self.assertEqual(imgs, ["https://img/a.jpg", "https://img/b.jpg", "https://img/c.jpg", ""])

    def test_item_prend_la_premiere_photo_valable(self):
        cand = {"id": "x", "titre_brut": "Grève à la SNCF", "score": {"total": 50}, "medias": ["Le Monde"],
                "articles": [{"source": "Le Monde — france", "titre": "Grève à la SNCF", "lien": "https://www.lemonde.fr/a", "image": "https://img/logo.png"},
                             {"source": "BBC", "titre": "Nouvelle grève prévue", "lien": "https://www.bbc.com/b", "image": "https://img/sncf.jpg"}]}
        it = d.a.construire_item(cand, [], [], "2026-12-07")
        self.assertEqual((it.get("image"), it.get("image_source")), ("https://img/sncf.jpg", "BBC"))
        self.assertFalse(d.a.image_valable("http://img/x.jpg"))      # jamais de lien non chiffré

    def test_carte_avec_credit_et_sans_photo(self):
        h = d.a.carte(item("p", 3, image="https://img/p.jpg", image_source="Le Monde"), self.J)
        self.assertIn('class="nw avec-photo"', h)
        self.assertIn('<img src="https://img/p.jpg" alt="Titre p &amp; suite" loading="lazy"', h)
        self.assertIn('referrerpolicy="no-referrer"', h)
        self.assertIn("Photo&nbsp;: Le Monde", h)
        self.assertLess(h.index("nw-fig"), h.index("nw-meta"))
        sans = d.a.carte(item("q", 3), self.J)                    # sans photo : visuel de repli de la matière, jamais de cadre vide
        self.assertIn('class="nw-fig sans-photo"', sans)
        self.assertIn('class="nw-repli"', sans)
        self.assertNotIn("<img", sans)

    def test_completer_images_limite_et_jamais_bloquant(self):
        don = {"genere_le": "2026-12-07", "jours": {"2026-12-07": [
            item("a", 3, liens=[{"source": "BBC", "url": "https://bbc/a"}]),
            item("b", 3, liens=[{"source": "RFI", "url": "https://rfi/b"}]),
            item("c", 3, liens=[{"source": "AFP", "url": "https://afp/c"}], image="https://deja/c.jpg"),
            item("e", 3, liens=[])]}}
        lus = []
        def lire(u):
            lus.append(u)
            return "https://img/" + u[-1] + ".jpg" if u.endswith("a") else None
        self.assertEqual(d.a.completer_images(don, lire=lire), 1)
        self.assertEqual(lus, ["https://bbc/a", "https://rfi/b"])
        self.assertEqual(don["jours"]["2026-12-07"][0]["image_source"], "BBC")
        self.assertEqual(d.a.completer_images(don, limite=0, lire=lire), 0)

    def test_photo_gardee_d_un_passage_a_l_autre(self):
        cand = {"id": "x", "rang": 1, "titre_brut": "Grève à la SNCF", "score": {"total": 50}, "medias": ["Le Monde"],
                "date_la_plus_recente": "2026-12-07T05:00:00Z",
                "articles": [{"source": "Le Monde", "titre": "Grève à la SNCF", "lien": "https://www.lemonde.fr/a"}]}
        veille = {"genere_le": "2026-12-07", "candidats": [cand]}
        histo = {"jours": {"2026-12-07": [{"id": "x", "liens": [], "image": "https://img/x.jpg", "image_source": "Le Monde"}]}}
        it = d.a.fusionner(histo, veille, archives=[])["jours"]["2026-12-07"][0]
        self.assertEqual(it["image"], "https://img/x.jpg")


class PhotoEditionAncienneTest(unittest.TestCase):
    J = dt.date(2026, 12, 7)

    def _carte(self, etat, date):
        it = item("w", 3, liens=[], couverture={"etat": etat, "date": date, "titre": "Une ancienne édition"})
        return d.a.carte(it, self.J)

    def test_edition_ancienne_donne_son_image(self):
        h = self._carte("ancien", "2026-08-30")
        self.assertIn('src="assets/social/topic-images/2026-08-30.jpg"', h)
        self.assertIn("Image de l’édition", h)
        self.assertIn("Nouveau développement", h)

    def test_edition_recente_donne_son_image(self):
        self.assertIn('src="assets/social/topic-images/2026-12-03.jpg"', self._carte("traite", "2026-12-03"))

    def test_image_introuvable_ou_sans_edition_pas_de_photo(self):
        self.assertNotIn("<img", self._carte("ancien", "2020-01-01"))        # aucun fichier pour cette date : repli de la matière
        self.assertNotIn("<img", d.a.carte(item("x", 3), self.J))           # état « non » : jamais d'image d'édition
        self.assertIn("sans-photo", d.a.carte(item("x", 3), self.J))

    def test_la_photo_du_media_reste_prioritaire(self):
        it = item("w", 3, image="https://img/p.jpg", image_source="Le Monde", couverture={"etat": "ancien", "date": "2026-08-30", "titre": "x"})
        h = d.a.carte(it, self.J)
        self.assertIn("https://img/p.jpg", h)
        self.assertNotIn("topic-images/2026-08-30", h)


class PhotoAccueilTest(unittest.TestCase):
    def test_vignette_et_credit_dans_l_encadre_de_l_accueil(self):
        bloc = d.bloc_accueil(donnees(item("a", 5, image="https://img/a.jpg", image_source="Le Monde"), item("b", 4, "sport"),
                                      item("c", 3, "economie-entreprises")))
        self.assertEqual(bloc.count("<img"), 1)                     # seul le sujet qui a une photo en montre une
        self.assertEqual(bloc.count("sans-photo"), 2)               # les deux autres ont le visuel de repli de leur matière
        self.assertRegex(bloc, r'<a href="actualite.html#n-a"><figure class="nw-fig"><span class="nw-repli"[^>]*>.*?</span><img src="https://img/a.jpg"')
        self.assertIn("Photo&nbsp;: Le Monde", bloc)
        self.assertIn(":has(> .nw-fig)", d.CSS_ACCUEIL)
        self.assertIn("position:absolute; z-index:0; inset:0 0 0 auto", d.CSS_ACCUEIL)   # photo à droite de la carte
        self.assertIn("linear-gradient(90deg, rgba(26,33,43,1.000) 0%", d.CSS_ACCUEIL)    # fondu long et doux (courbe en cosinus)


class ResumeCompletAccueilTest(unittest.TestCase):
    def test_resume_jamais_coupe_sur_l_accueil(self):
        long = "Une phrase assez longue pour dépasser deux lignes sur un téléphone. " * 3 + "Fin."
        bloc = d.bloc_accueil(donnees(item("a", 5, en_clair=long), item("b", 4, "sport"), item("c", 3, "economie-entreprises")))
        self.assertIn(long.strip(), bloc)                        # texte complet dans la page
        self.assertNotIn("line-clamp", d.CSS_ACCUEIL)            # et aucune coupure à l'affichage


class ScenarioProbableTest(unittest.TestCase):
    """Le bandeau « Scénario publié » prend la couleur du scénario le plus probable de l'édition."""

    def _racine(self, favorable, stable, degrade):
        import tempfile
        d = Path(tempfile.mkdtemp())
        (d / "archives").mkdir()
        cartes = "".join(f'<article class="card" data-kind="{k}"><div class="gauge-num">{p}%</div><h3>t</h3></article>'
                         for k, p in (("favorable", favorable), ("stable", stable), ("degrade", degrade)))
        (d / "archives" / "2026-12-02.html").write_text(cartes, encoding="utf-8")
        return d

    def test_trois_couleurs(self):
        for triplet, attendu in (((60, 25, 15), "favorable"), ((20, 55, 25), "stable"), ((15, 30, 55), "degrade")):
            sp = d.a.scenario_probable("2026-12-02", self._racine(*triplet))
            self.assertEqual(sp[0], attendu)

    def test_egalite_ou_page_absente_reste_neutre(self):
        self.assertIsNone(d.a.scenario_probable("2026-12-02", self._racine(40, 40, 20)))
        self.assertIsNone(d.a.scenario_probable("2025-01-01", self._racine(60, 25, 15)))
        self.assertIsNone(d.a.scenario_probable("pas-une-date"))

    def test_bandeau_colore_sur_la_page_reelle(self):
        html = d.a.statut_scenario({"etat": "traite", "date": "2026-12-02", "titre": "Q ?"})
        self.assertIn("st-publie st-stable", html)
        self.assertIn("Stable&nbsp;45", html)


class ReferencementPageTest(unittest.TestCase):
    def donnees(self):
        return {"genere_le": "2026-12-10", "sources": {}, "jours": {"2026-12-10": [item(str(i), 3, medias=["m"] * (i + 1), date="2026-12-10", recent="2026-12-10T05:00:00Z",
                liens=[{"source": "Le Monde", "url": f"https://x.fr/{i}", "titre": "t"}]) for i in range(12)]}}

    def test_titre_et_description_courts(self):
        h = d.a.rendre_page(self.donnees())
        titre = h.split("<title>")[1].split("</title>")[0]
        desc = h.split('<meta name="description" content="')[1].split('"')[0]
        self.assertLessEqual(len(titre.replace("&#x27;", "'")), 60)
        self.assertLessEqual(len(desc.replace("&#x27;", "'")), 155)

    def test_toute_photo_a_un_texte_alternatif(self):
        h = d.a.carte(item("p", 3, image="https://img/p.jpg", image_source="Le Monde"), d.a.dt.date(2026, 12, 10))
        self.assertIn('alt="Titre p &amp; suite"', h)

    def test_liste_des_plus_importantes_pointe_vers_la_page(self):
        import json
        ld = d.a.json_ld(self.donnees())
        liste = json.loads(ld.split(">", 1)[1].rsplit("<", 1)[0].replace("<\\/", "</"))["@graph"][0]["mainEntity"]["itemListElement"]
        self.assertEqual(len(liste), d.a.NB_TOP)
        self.assertTrue(all(x["url"].startswith(d.a.URL + "#n-") for x in liste))
        self.assertEqual([x["position"] for x in liste], list(range(1, d.a.NB_TOP + 1)))


class EtiquetteClimatTest(unittest.TestCase):
    J = dt.date(2026, 12, 10)

    def test_etiquette_risk_off_avec_les_mots_trouves(self):
        h = d.a.carte(item("a", 3, climat={"sens": "off", "portee": 2, "facteur": "attaque, sanction"}), self.J)
        self.assertIn('<span class="nw-rk rk-off" title="Mots-clés : attaque, sanction"><span aria-hidden="true">🌧️</span> 3/10</span>', h)

    def test_etiquette_risk_on(self):
        self.assertIn('class="nw-rk rk-on"', d.a.carte(item("b", 3, climat={"sens": "on", "portee": 1, "facteur": "accord"}), self.J))

    def test_hors_score_quand_aucun_mot_cle(self):
        h = d.a.carte(item("c", 3), self.J)
        self.assertIn('class="nw-rk rk-na"', h)
        self.assertIn(">hors score</span>", h)
