import datetime as dt
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decryptage as d  # noqa: E402
import decryptage_publication as p  # noqa: E402

QUAND = dt.datetime(2026, 12, 24, 13, 0, tzinfo=p.PARIS)
FICHE = {"statut": "brouillon", "problemes": [], "sources": ["https://www.bbc.com/a", "https://example.org/b"],
         "article": {"titre": "Ukraine : SpaceX bride Starlink", "chapeau": "Deux phrases. Voici l'essentiel.", "image": "satellite",
                     "sections": [{"intertitre": "Les faits", "paragraphes": [{"texte": "Un <texte> & sa suite ; voici.", "faits": [1]}]}],
                     "lexique": [{"terme": "drone", "definition": "Aéronef sans pilote."}]}}
SUJET = {"id": "abc", "titre": "SpaceX bride Starlink en Ukraine", "domaine": "international"}


class Publication(unittest.TestCase):
    def setUp(self):
        self.racine = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.racine)
        (self.racine / "sitemap.xml").write_text("<urlset>\n</urlset>\n", encoding="utf-8")
        (self.racine / "sitemap-news.xml").write_text("<urlset></urlset>", encoding="utf-8")

    def publier(self, fiche=FICHE):
        return p.publier(fiche, SUJET, self.racine, photo=lambda *_: (b"jpg", "Auteur", 7), maintenant=QUAND)

    def test_page_index_et_plans(self):
        entree = self.publier()
        page = (self.racine / entree["chemin"]).read_text(encoding="utf-8")
        for attendu in ('"@type": "NewsArticle"', f'rel="canonical" href="https://lesscenarios.fr/{entree["chemin"]}"',
                        "Un &lt;texte&gt; &amp; sa suite\u00a0; voici.", "bbc.com", "<title>Ukraine\u00a0: SpaceX bride Starlink — Scénario</title>"):
            self.assertIn(attendu, page)
        self.assertIn("max-image-preview:large", page)                      # la photo en grand dans Google Actualités et Discover
        fiches = self.racine / "data" / "decryptages.json"                  # titre corrigé après la parution : le plan d'actualités suit
        fiches.write_text(fiches.read_text(encoding="utf-8").replace("SpaceX bride Starlink", "SpaceX freine Starlink"), encoding="utf-8")
        p.inscrire_dans_les_plans(self.racine, QUAND)                       # sans doublon
        self.assertIn("SpaceX freine Starlink", (self.racine / "sitemap-news.xml").read_text(encoding="utf-8"))
        for plan in ("sitemap.xml", "sitemap-news.xml"):
            self.assertEqual((self.racine / plan).read_text(encoding="utf-8").count(entree["chemin"]), 1)
        self.assertIn(entree["nom"], (self.racine / "decryptages/index.html").read_text(encoding="utf-8"))
        self.assertEqual((self.racine / "sitemap.xml").read_text(encoding="utf-8").count("decryptages/</loc>"), 1)
        self.assertEqual(p.index(self.racine)[0]["sujet"], "abc")

    def test_trente_secondes_chrono(self):
        cartes = [{"titre": "Un fait", "texte": "Une phrase </script> courte."}]
        page = (self.racine / self.publier(dict(FICHE, cartes=cartes))["chemin"]).read_text(encoding="utf-8")
        self.assertIn('class="art-chrono" hidden>30 secondes chrono</button>', page)
        donnees = json.loads(page.split('id="chrono">')[1].split("</script>")[0])
        self.assertEqual([x["texte"] for x in donnees["pages"]], ["Deux phrases.", "Une phrase </script> courte."])
        self.assertEqual(p.avec_chrono(page, dict(titre="T", chapeau="C.", cartes=cartes)), page)      # jamais deux fois
        for sans in ([], [{"titre": "Trop long", "texte": "mot " * 130}]):
            self.assertEqual(p.avec_chrono("<body></body>", dict(titre="T", chapeau="C.", cartes=sans)), "<body></body>")

    def test_unites_et_espaces(self):
        self.assertEqual(p.typographier("Limite de 80 mph : 5 % sur 3 000 km"), "Limite de environ 130\u00a0km/h\u00a0: 5\u00a0% sur 3\u00a0000\u00a0km".replace("de environ", "d’environ"))

    def test_article_refuse_non_publie(self):
        with self.assertRaises(ValueError):
            self.publier(dict(FICHE, problemes=["doute"]))
        self.assertEqual(p.index(self.racine), [])


def article(texte, faits=(1,)):
    parties = [{"intertitre": "Une partie", "paragraphes": [{"texte": t, "faits": list(faits)}]} for t in (texte, "La restriction est levée.")]
    return {"titre": "Les restrictions", "chapeau": "La restriction est levée.", "sections": parties, "lexique": []}


FAITS = [{"id": 1, "fait": "SpaceX a levé la restriction, qui touchait 340 milliards de liaisons.", "preuves": []}]


class Garde(unittest.TestCase):
    def raisons(self, texte):
        return " | ".join(d.problemes_du_texte(article(texte), FAITS, []))

    def test_controle_phrase_par_phrase(self):
        self.assertEqual(self.raisons("SpaceX a levé 340 milliards de restrictions."), "")
        self.assertIn("supposition", self.raisons("La restriction pourrait revenir."))
        self.assertIn("340M", self.raisons("Elle touchait 340 millions de liaisons."))
        self.assertIn("en lettres", self.raisons("Elle touchait douze liaisons."))
        self.assertIn("aucun fait", " ".join(d.problemes_du_texte(article("Un texte.", faits=()), FAITS, [])))
        self.assertIn("incomplet", " ".join(d.problemes_du_texte({"titre": "T"}, FAITS, [])))

    def test_seule_la_phrase_fautive_est_retiree(self):
        a = article("SpaceX a levé la restriction. Elle touchait 12 liaisons.")
        propre = d.elaguer(a, d.problemes_du_texte(a, FAITS, []))
        self.assertEqual(propre["sections"][0]["paragraphes"][0]["texte"], "SpaceX a levé la restriction.")

    def test_unites_et_medias(self):
        self.assertEqual(d.nombres("340 milliards, 5 %"), d.nombres("$340bn and 5 percent"))
        self.assertEqual(d.media("https://www.bbc.co.uk/x"), d.media("https://bbc.com/y"))
        self.assertNotEqual(d.media("https://www.independent.co.uk/x"), d.media("https://www.telegraph.co.uk/y"))

    def test_deux_modeles_relisent(self):
        self.assertEqual(len(set(d.RELECTEURS)), 2)
        self.assertNotEqual(d.RELECTEURS[0], d.REDACTEUR)

    def test_sujet_deja_traite(self):
        publies = [{"sujet": "x", "sujet_titre": "SpaceX bride Starlink en Ukraine", "jour": "2026-12-20"}]
        titre = "Ukraine : Starlink bridé par SpaceX"
        self.assertTrue(d.deja_traite({"id": "y", "titre": titre, "date": "2026-12-24"}, publies))
        self.assertFalse(d.deja_traite({"id": "y", "titre": titre, "date": "2027-01-10"}, publies))
        cuba = [{"sujet": "z", "sujet_titre": "Pourquoi Cuba est la cible des États-Unis", "titre": "Pourquoi les États-Unis frappent Cuba, l’île des vacances", "jour": "2026-12-28"}]
        self.assertTrue(d.deja_traite({"id": "y", "titre": "Les États-Unis mènent une frappe militaire contre un site de drones à Cuba", "date": "2026-12-29"}, cuba))
        self.assertFalse(d.deja_traite({"id": "y", "titre": "Le Sénat vote le budget de la Sécurité sociale", "date": "2026-12-29"}, cuba))
        self.assertFalse(d.deja_traite({"id": "y", "titre": "Le budget est voté au Sénat", "date": "2026-12-24"}, publies))


class Automatique(unittest.TestCase):
    """Le passage complet, sans réseau ni modèle."""
    def setUp(self):
        self.racine = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.racine)
        self.reglage = self.racine / "decryptage.json"
        (self.racine / "actualites.json").write_text(json.dumps([{
            "id": "abc", "titre": "SpaceX bride Starlink", "date": "2026-12-24", "importance_note": 5, "domaine_slug": "tech",
            "source": "A, B, C", "liens": ["https://a.fr/1", "https://b.fr/1", "https://c.fr/1"]}]), encoding="utf-8")

    def lancer(self, actif=True, quand=QUAND, reglage=None, **remplacements):
        self.reglage.write_text(json.dumps({"actif": actif, **(reglage or {})}), encoding="utf-8")
        defauts = {"REGLAGE": self.reglage, "ACTUALITES": self.racine / "actualites.json", "choisir": lambda liste, *_: liste[0],
                   "lire_sources": lambda liens: [{"url": u, "texte": "t"} for u in liens], "produire": lambda *_: {"statut": "refusé", "motif": "essai"}}
        with mock.patch.multiple(d, **{**defauts, **remplacements}), mock.patch.object(p, "index", lambda *_: []):
            texte = d.automatique("k", quand)
        return texte, json.loads(self.reglage.read_text(encoding="utf-8"))

    def test_interrupteur_et_heure(self):
        self.assertEqual(self.lancer(actif=False)[0], "inactif")
        self.assertEqual(self.lancer(quand=QUAND.replace(hour=5))[0], "rien à faire à ce passage")

    def test_un_article_le_matin_un_second_sur_une_nouvelle_majeure(self):
        """31 décembre 2026 : 11 h chaque jour, 17 h 30 seulement si le sujet le mérite."""
        sujet = lambda i, titre, note, date="2026-12-24": {"id": i, "titre": titre, "date": date, "importance_note": note, "domaine_slug": "tech", "source": "A, B, C",
                                                           "liens": [f"https://{m}.fr/{i}" for m in "abc"]}
        (self.racine / "actualites.json").write_text(json.dumps([sujet("hier", "Puces électroniques interdites", 4, "2026-12-23"), sujet("jour", "Tarif ferroviaire augmenté", 4)]), encoding="utf-8")
        paru = lambda h: [{"jour": "2026-12-24", "publie_le": f"2026-12-24T{h}:20:00+01:00", "sujet": "z", "titre": "Autre affaire"}]
        def passage(heure, parus=(), reglage=None):
            self.reglage.write_text(json.dumps({"actif": True, **(reglage or {})}), encoding="utf-8")
            vus = []
            with mock.patch.multiple(d, REGLAGE=self.reglage, ACTUALITES=self.racine / "actualites.json", APERCUS=self.racine, choisir=lambda liste, *_: liste[0],
                                     classer=lambda liste, *_: liste, lire_sources=lambda liens: [{"url": u, "texte": "t"} for u in liens],
                                     produire=lambda s, *_: vus.append(s["id"]) or {"statut": "refusé", "motif": "x"}), \
                    mock.patch.object(p, "index", lambda *_: list(parus)), mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"} if heure < 12 else {}):
                d.automatique("k", QUAND.replace(hour=heure))
            return vus
        self.assertEqual(passage(7), ["hier", "jour"])                      # la veille au soir compte ; l'édition de demain n'est pas attendue
        self.assertEqual(passage(9, paru("07")), [])                        # un seul par demi-journée
        self.assertEqual(passage(15), ["jour"])                             # rien ce matin : comme avant
        self.assertEqual(passage(15, paru("07")), [])                       # un article ce matin, aucune nouvelle majeure : pas de second
        (self.racine / "actualites.json").write_text(json.dumps([sujet("fort", "Tarif ferroviaire augmenté", 5)]), encoding="utf-8")
        self.assertEqual(passage(15, paru("07")), ["fort"])
        self.assertEqual(passage(18, paru("07")), [])                       # trop tard pour 17 h 30
        self.assertEqual(passage(15, paru("07") + paru("13")), [])
        (self.racine / "2026-12-24.content.json").write_text('{"h1": "Le tarif ferroviaire va-t-il encore être augmenté ?"}', encoding="utf-8")
        self.assertEqual(passage(7), [])                                    # déjà l'affaire du scénario de 9 h

    def test_refus_sans_publication(self):
        with mock.patch.object(p, "publier") as publier:
            texte, reglage = self.lancer()
        publier.assert_not_called()
        self.assertIn("refusé", texte)
        self.assertEqual((reglage["dernier_essai"], reglage["erreurs"], reglage["actif"]), ("2026-12-24", [], True))

    def test_apres_un_refus_le_passage_suivant_essaie_un_autre_sujet(self):
        essais = []
        sujets = [{"id": str(i), "titre": titre, "date": "2026-12-24", "importance_note": 5, "domaine_slug": "tech", "source": "A, B, C",
                   "liens": [f"https://{m}.fr/{i}" for m in "abc"]} for i, titre in enumerate((
                       "Trêve hivernale fragile", "Puces électroniques interdites", "Médicament pancréas autorisé", "Budget sénatorial rejeté", "Tarif ferroviaire augmenté"))]
        (self.racine / "actualites.json").write_text(json.dumps(sujets), encoding="utf-8")
        self.reglage.write_text('{"actif": true}', encoding="utf-8")
        with mock.patch.multiple(d, REGLAGE=self.reglage, ACTUALITES=self.racine / "actualites.json", choisir=lambda liste, *_: liste[0],
                                 classer=lambda liste, *_: liste[::-1], lire_sources=lambda liens: [{"url": u, "texte": "t"} for u in liens],
                                 produire=lambda s, *_: essais.append(s["id"]) or {"statut": "refusé", "motif": "x"}), \
                mock.patch.object(p, "index", lambda *_: []):
            for _ in range(3):
                dernier = d.automatique("k", QUAND)
        self.assertEqual(essais, ["4", "3", "2", "1"])          # deux par passage, quatre par jour, jamais deux fois le même
        self.assertEqual(dernier, "rien à faire à ce passage")

    def test_les_autres_medias_du_sujet_sont_lus(self):
        import actualite, veille_flux
        arts = [{"source": f"M{i}", "media": f"M{i}", "titre": "Un médicament autorisé en France", "lien": f"https://m{i}.fr/1"} for i in range(15)]
        lire = veille_flux.a_lire(arts + [dict(arts[0], lien="https://m0.fr/2"), dict(arts[1], media="X", lien="http://x.fr/1")])
        self.assertEqual((len(lire), lire[0]), (12, "https://m0.fr/1"))
        fiche = actualite.construire_item({"id": "a", "titre_brut": arts[0]["titre"], "articles": arts[:3], "a_lire": lire, "medias": []}, [], [], "2026-12-25")
        self.assertEqual((len(fiche["liens"]), len(fiche["a_lire"])), (3, 12))
        self.assertEqual(len(d.liens_du_sujet({"id": "a", "titre": "x", "liens": [l["url"] for l in fiche["liens"]], "a_lire": lire}, [])), 12)

    def test_classement_des_sujets(self):
        liste = [{"titre": t} for t in "abcd"]
        with mock.patch.object(d, "demander", lambda *a, **k: {"numeros": [2, 9, 2, "x", 0]}):
            self.assertEqual([x["titre"] for x in d.classer(liste, "k", [])], ["c", "a", "b", "d"])
        with mock.patch.object(d, "demander", side_effect=OSError):
            self.assertEqual(d.classer(liste, "k", []), liste)

    def test_budget_du_jour(self):
        texte, reglage = self.lancer(reglage={"dernier_essai": "2026-12-24", "cout": 0.2})
        self.assertIn("0.20 $ déjà dépensés", texte)
        payer = lambda s, cle, sources, couts: couts.append({"cout": 0.08}) or {"statut": "refusé", "motif": "x"}
        texte, reglage = self.lancer(reglage={"dernier_essai": "2026-12-23", "cout": 0.2}, produire=payer)      # la veille ne compte pas
        self.assertEqual((texte.count("refusé"), reglage["cout"]), (1, 0.08))
        self.assertEqual(self.lancer(reglage={"dernier_essai": "2026-12-24", "cout": 0.05}, produire=payer)[1]["cout"], 0.13)      # la journée s'additionne

    def test_un_jour_sans_article_est_explique(self):
        for reglage, attendu in (({"actif": True}, "aucun essai aujourd'hui"), ({"actif": False}, None), ({"actif": True, "retire_le": "2026-12-24"}, None),
                                 ({"actif": True, "dernier_essai": "2026-12-24", "bilan": ["refusé (x)"]}, "refusé (x)")):
            self.reglage.write_text(json.dumps(reglage), encoding="utf-8")
            with mock.patch.object(d, "REGLAGE", self.reglage), mock.patch.object(p, "index", lambda *_: []):
                self.assertEqual(d.absence("2026-12-24"), attendu)
            with mock.patch.object(d, "REGLAGE", self.reglage), mock.patch.object(p, "index", lambda *_: [{"jour": "2026-12-24"}]):
                self.assertIsNone(d.absence("2026-12-24"))

    def test_une_panne_est_notee(self):
        def panne(*_):
            raise ValueError("réponse illisible")
        self.assertIn("illisible", self.lancer(produire=panne)[1]["erreurs"][0])


class ArticleDuSujetTest(unittest.TestCase):
    P = [{"sujet": "a", "sujet_titre": "SpaceX dit avoir ralenti Starlink en Ukraine pour des drones", "jour": "2026-12-24", "liens": ["https://x.fr/1"]}]

    def test_meme_affaire_reconnue_et_pas_une_autre(self):
        f = lambda **k: p.article_du_sujet(dict({"id": "b", "titre": "Autre sujet", "date": "2026-12-24"}, **k), self.P)
        self.assertTrue(f(id="a"))
        self.assertTrue(f(liens=["https://x.fr/1"]))
        self.assertTrue(f(liens=[{"url": "https://x.fr/1", "source": "X"}]))        # forme de data/actualite.json
        self.assertTrue(f(titre="SpaceX reconnaît avoir limité Starlink en Ukraine"))
        self.assertIsNone(f())
        self.assertIsNone(f(titre="SpaceX réussit un vol de Starship"))
        self.assertIsNone(f(titre="SpaceX reconnaît avoir limité Starlink en Ukraine", date="2026-11-01"))
        vague = [{"sujet": "z", "sujet_titre": "Budget : ce qui change en France depuis janvier pour les retraités", "jour": "2026-12-24", "liens": []}]
        self.assertIsNone(p.article_du_sujet({"id": "t", "titre": "Des boîtes de thon vendues en France depuis janvier rappelées", "date": "2026-12-24"}, vague))      # 1er janvier 2027


class Tableau(unittest.TestCase):
    def test_facultatif_et_texte_protege(self):
        self.assertEqual(p.tableau(None), "")
        t = p.tableau({"entetes": ["Pays", "Âge"], "lignes": [["Grèce", "15 ans"], ["<b>", "16 ans"]]})
        self.assertEqual(t.count("<tr>"), 3)
        self.assertNotIn("<b>", t)


class Reunir(unittest.TestCase):
    def test_un_article_publie_entre_temps_reste(self):
        import json, tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / "data").mkdir(), (r / "decryptages").mkdir()
            a, b, c = ({"chemin": f"decryptages/{n}.html", "publie_le": f"2026-12-31T{h}:00:00+00:00"} for n, h in (("a", 12), ("b", 11), ("c", 10)))
            (r / "data" / "decryptages.json").write_text(json.dumps([a]), encoding="utf-8")
            for x in (a, b):
                (r / x["chemin"]).write_text("x", encoding="utf-8")
            with mock.patch.object(p, "page_liste", return_value=""), mock.patch.object(p, "inscrire_dans_les_plans"):
                self.assertEqual(p.reunir([b, c], r), 1)                    # c n'a pas de page : retiré entre-temps, il ne revient pas
            self.assertEqual([x["chemin"] for x in p.index(r)], [b["chemin"], a["chemin"]])


class PlaceSelonImportance(unittest.TestCase):
    def test_rang(self):
        d = {"sujet": "x", "sujet_titre": "", "jour": "2026-12-28", "liens": ["u"]}
        n = lambda k: {"id": str(k), "note": k, "titre": "", "liens": []}
        sur = lambda k: [{"id": "x", "note": k, "titre": "", "liens": []}]
        une = [n(5), n(4), n(2), n(4)]
        self.assertEqual(p.place(d, une, sur(4)), 2)
        self.assertEqual(p.place(d, une, sur(5)), 1)       # jamais devant la première actualité
        self.assertEqual(p.place(d, [n(3), n(3)], sur(5)), 1)
        self.assertEqual(p.place(d, une, sur(1)), 4)
        self.assertEqual(p.place(d, une, []), 2)


if __name__ == "__main__":
    unittest.main()
