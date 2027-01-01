import datetime as dt
import json
import sys
import tempfile
import unittest
from unittest import mock
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reseaux as r  # noqa: E402


# Des titres vraiment différents : deux actualités au titre voisin passent pour le même sujet (une seule est diffusée).
TITRES = {"a": "Un séisme meurtrier frappe le nord-ouest de la Chine", "b": "Le Sénat adopte le budget de l'État après un long débat",
          "c": "Grève nationale dans les transports avant les fêtes", "d": "Le Brésil remporte la finale du tournoi de rugby",
          "e": "Découverte d'une nouvelle espèce de grenouille en Amazonie", "loto": "Le Loto du week-end remis en jeu",
          "sans": "Une exposition sur Matisse ouvre à Nice"}


def item(i, titre=None, image="https://x.fr/p.jpg", n=4):
    titre = titre or TITRES.get(i, f"Sujet sans rapport numéro {i}")
    return {"id": i, "titre": titre, "titre_fr": titre, "domaine": "international", "date": "2026-12-12", "note": n,
            "medias": list("ABCDEFGH"), "couverture_medias": 2, "en_clair": "Résumé court.", "image": image, "image_source": "Média"}


class PhotoGrandeTest(unittest.TestCase):
    def test_bbc_et_le_monde_passent_en_grande_taille(self):
        self.assertIn("/standard/1024/", r.photo_grande("https://ichef.bbci.co.uk/ace/standard/240/x/y.jpg"))
        self.assertIn("/1288/644/60/0/", r.photo_grande("https://img.lemde.fr/2026/12/12/90/0/2979/1489/644/322/60/0/a.jpg"))

    def test_japan_times_passe_de_la_miniature_a_l_original(self):
        self.assertEqual(r.photo_grande("https://www.japantimes.co.jp/japantimes/uploads/images/2026/12/13/thumbs/400x400/578990.jpg"),
                         "https://www.japantimes.co.jp/japantimes/uploads/images/2026/12/13/578990.jpg")

    def test_autre_adresse_inchangee_et_vide_accepte(self):
        self.assertEqual(r.photo_grande("https://exemple.fr/a.jpg"), "https://exemple.fr/a.jpg")
        self.assertEqual(r.photo_grande(""), "")


class FluxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        quatre = mock.patch.dict(r.NB_PAR_CRENEAU, {"matin": 4, "midi": 3, "apres-midi": 3, "soir": 4})          # le tri se vérifie avec assez de places ; le vrai nombre est un réglage
        quatre.start()
        self.addCleanup(quatre.stop)
        r.DOSSIER = self.tmp / "img"
        r.FLUX = self.tmp / "feed.xml"
        r.ETAT = self.tmp / "etat.json"
        r.CARROUSEL_JSON, r.DOSSIER_CARROUSEL = self.tmp / "carrousel.json", self.tmp / "carrousel"
        r.METEO_JSON, r.DOSSIER_METEO = self.tmp / "meteo-pub.json", self.tmp / "meteo"
        self.appels = []
        self._tel = r.telecharger_photo
        r.telecharger_photo = lambda url, dest: (dest.write_bytes(b"JPG") or dest) if url else None       # pas de réseau : une adresse = une photo
        self.addCleanup(lambda: setattr(r, "telecharger_photo", self._tel))
        self._pf = r.point_focal_de
        r.point_focal_de = lambda it: None                     # pas de réseau non plus pour le point focal
        self.addCleanup(lambda: setattr(r, "point_focal_de", self._pf))
        self._choix = r.diff.choix_du_jour
        r.diff.choix_du_jour = lambda donnees, nb, aujourdhui=None: list(donnees["jours"]["2026-12-12"])[:nb]
        self.addCleanup(lambda: setattr(r.diff, "choix_du_jour", self._choix))

        def faux(donnees, sortie, photo=None):
            self.appels.append((donnees["title"], photo))
            sortie.write_bytes(b"PNG")
        self.faux = faux
        self.donnees = {"genere_le": "2026-12-12", "jours": {"2026-12-12": [item("a", "Un"), item("b", "Deux")]}}

    def test_une_image_est_produite_avec_sa_photo(self):
        imgs = r.generer_images(self.donnees, self.faux)
        self.assertEqual(len(imgs), 2)
        self.assertTrue(all(p is not None for _, p in self.appels))

    def test_sans_photo_l_actualite_n_est_pas_diffusee_et_laisse_sa_place(self):
        self.donnees["jours"]["2026-12-12"] = [item("sans", image=""), item("a"), item("b"), item("c"), item("d")]
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, {}, "soir")]
        self.assertEqual(ids, ["a", "b", "c", "d"])                 # « sans » est écartée, les places vont aux suivantes
        self.assertFalse((r.DOSSIER / "2026-12-12-sans.jpg").exists())

    def test_une_image_deja_ecrite_n_est_pas_refaite(self):
        r.generer_images(self.donnees, self.faux)
        n = len(self.appels)
        r.generer_images(self.donnees, self.faux)
        self.assertEqual(len(self.appels), n)

    def test_une_actualite_deja_diffusee_n_est_pas_reprise(self):
        etat = {"2026-12-11-a.jpg": {"id": "a", "jour": "2026-12-11", "vu": "2026-12-11T09:00:00+00:00", "creneau": "matin"}}
        imgs = r.generer_images(self.donnees, self.faux, etat)
        self.assertEqual([it["id"] for _, it, _ in imgs], ["b"])

    def test_meme_article_source_sous_un_autre_identifiant_n_est_pas_repris(self):
        """La page renomme parfois une actualité : mêmes articles sources, nouvel identifiant."""
        etat = {"2026-12-12-a.jpg": {"id": "ancien", "jour": "2026-12-12", "vu": "2026-12-12T08:00:00+00:00",
                                     "creneau": "matin", "urls": ["https://x.fr/1"]}}
        self.donnees["jours"]["2026-12-12"] = [dict(item("nouveau", "Renommée"), liens=[{"url": "https://x.fr/1"}]), item("autre")]
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, etat)]
        self.assertEqual(ids, ["autre"])

    def test_places_par_creneau_et_note_minimale(self):
        self.donnees["jours"]["2026-12-12"] = [item("loto", n=1), item("a"), item("b"), item("c"), item("d")]
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, {}, "soir")]
        self.assertEqual(ids, ["a", "b", "c", "d"])                 # le Loto (note 1) est écarté, puis 4 au plus
        self.donnees["jours"]["2026-12-12"] = [item(c) for c in "abcde"]
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, {}, "matin")]
        self.assertEqual(ids, ["a", "b", "c", "d"])            # le matin aussi : 4

    def test_celles_deja_prises_au_creneau_comptent(self):
        self.donnees["jours"]["2026-12-12"] = [item(c) for c in "abcde"]
        etat = {"2026-12-12-a.jpg": {"id": "a", "jour": "2026-12-12", "vu": "2026-12-12T07:00:00+00:00", "creneau": "matin"}}
        ids = [it["id"] for _, it, _ in r.generer_images(self.donnees, self.faux, etat, "matin")]
        self.assertEqual(ids, ["b", "c", "d"])                 # 4 places au matin, une déjà prise

    def test_creneaux_de_paris(self):
        utc = lambda h: dt.datetime(2026, 12, 12, h, 5, tzinfo=dt.timezone.utc)
        self.assertEqual(r.creneau_de(utc(7)), "matin")        # 8 h à Paris
        self.assertEqual(r.creneau_de(utc(17)), "soir")        # 18 h à Paris
        self.assertIsNone(r.creneau_de(utc(4)))                # 5 h
        self.assertEqual(r.creneau_de(utc(12)), "midi")        # 13 h à Paris
        self.assertEqual(r.creneau_de(utc(14)), "apres-midi")  # 15 h à Paris

    def test_meme_information_tournee_autrement(self):
        for x, y in (("SpaceX reconnaît avoir limité Starlink en Ukraine", "Guerre en Ukraine : pourquoi SpaceX bride Starlink"),
                     ("Le cinéaste Clint Eastwood est mort à 96 ans", "Clint Eastwood, acteur et réalisateur oscarisé, meurt à 96 ans")):
            self.assertTrue(r.meme_sujet(x, y))
        for x, y in (("Présidentielle 2027 : David Lisnard, son programme et les critiques", "Les dates de l'élection présidentielle 2027 avancées"),
                     ("Belgique : le Premier ministre présente sa démission", "Espagne : le Premier ministre reçoit les syndicats")):
            self.assertFalse(r.meme_sujet(x, y))

    def test_les_images_de_plus_d_une_semaine_sont_effacees(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            d = r.Path(t)
            for nom in ("2026-12-17-a.jpg", "2026-12-18-b.jpg", "2026-12-25-c.jpg", "sans-date.png"):
                (d / nom).write_bytes(b"x")
            (d / "2026-12-13").mkdir()
            (d / "2026-12-13" / "00.jpg").write_bytes(b"x")
            self.assertEqual(r.nettoyer("2026-12-25", (d,)), 2)
            self.assertEqual(sorted(f.name for f in d.iterdir()), ["2026-12-18-b.jpg", "2026-12-25-c.jpg", "sans-date.png"])

    def test_meme_affaire_sous_deux_titres_sans_mots_communs(self):
        x = ("Cyberattaque au ministère de l'Intérieur : le système Hesperis suspendu, la DGSI enquête",
             "Le ministère a suspendu Hesperis, le système de messagerie des téléphones professionnels de ses agents. La DGSI a été saisie pour enquêter.")
        y = ("Le ministère de l'Intérieur visé par deux piratages, dont un au profit d'une puissance étrangère",
             "La DGSI, service de sécurité intérieure, enquête sur des connexions malveillantes au système de gestion des téléphones mobiles professionnels.")
        self.assertFalse(r.meme_affaire(x[0], y[0]))
        self.assertTrue(r.meme_recit(*x, *y))
        self.assertFalse(r.meme_recit(*x, "Le ministère de l'Intérieur recrute 500 policiers", "Les concours ouvrent en janvier dans toute la France."))
        self.assertFalse(r.meme_recit(*x, y[0], ""))

    def test_kiev_ne_revient_pas_sous_un_autre_titre(self):
        self.assertTrue(r.meme_affaire("Kiev frappée par la Russie avant une trêve de Noël", "Nouvelles frappes russes sur Kiev et Zaporijjia avant la trêve de Noël"))
        self.assertFalse(r.meme_affaire("Les États-Unis mènent des exercices militaires près de Cuba", "La météo perturbe les transports aux États-Unis"))
        # 29 décembre 2026 : « trois » et « 000 morts » faisaient passer deux nouvelles sans rapport pour des redites
        self.assertFalse(r.meme_affaire("Une attaque russe fait trois morts à Zaporijjia, dans le sud de l'Ukraine", "Attaque raciste contre trois enfants noirs à Lisieux"))
        self.assertFalse(r.meme_affaire("Le bilan des morts à Gaza atteint 75 000 personnes", "Le virus Ebola a fait plus de 7 000 morts en République démocratique du Congo"))
        self.assertFalse(r.meme_affaire("Emmanuel Macron écrit au président iranien", "Emmanuel Macron annonce un traitement contre le cancer"))
        fiches = {"jours": {"2026-12-24": [{"id": "a", "doublon_de": "b"}, {"id": "b", "doublon_de": "c"}, {"id": "c"}]}}
        self.assertEqual(r.fiche_principale(fiches), {"a": "c", "b": "c", "c": "c"})

    def test_decryptage_part_partout_meme_apres_la_nouvelle(self):
        quand = r.dt.datetime(2026, 12, 24, 12, 30, tzinfo=r.dt.timezone.utc)
        etat = {"a.jpg": {"id": "x", "jour": "2026-12-24", "vu": quand.isoformat(), "titre": "SpaceX reconnaît avoir limité Starlink en Ukraine"}}
        d = {"jour": "2026-12-24", "titre": "Guerre en Ukraine : pourquoi SpaceX bride Starlink", "chemin": "decryptages/t.html", "chapeau": "C",
             "domaine": "International", "credit": "A", "image": "absente.jpg"}
        import tempfile
        from unittest import mock
        # Le décryptage explique, il ne répète pas : il part partout, même après la nouvelle (propriétaire, 30 décembre 2026).
        with tempfile.TemporaryDirectory() as t, mock.patch.object(r, "DOSSIER", r.Path(t)):
            [f] = r.ajouter_decryptage(etat, quand, lambda _d, f, _p: f.write_bytes(b"jpg"), [d])
        self.assertEqual(etat[f.name]["reseaux"], ["facebook", "threads", "instagram"])

    def test_elargit_aux_importantes_et_un_seul_sujet_par_creneau(self):
        import tempfile
        from unittest import mock
        sujets = {1: "Séisme au Japon", 2: "Beyrouth sous les bombes", 3: "Nouvelles bombes sur Beyrouth", 4: "Marché de Lyon", 5: "Accord climatique signé"}
        fiche = lambda n, note, theme="": {"id": f"f{n}", "titre": sujets[n], "note": note, "domaine": "international", "theme": theme, "medias": list("ABCDEFGH")}
        tete, large = [fiche(1, 4)], [fiche(1, 4), fiche(2, 4, "Proche-Orient"), fiche(3, 4, "Proche-Orient"), fiche(4, 3), fiche(5, 5)]
        with tempfile.TemporaryDirectory() as t, mock.patch.object(r, "DOSSIER", r.Path(t)), mock.patch.object(r.diff, "choix_du_jour", lambda d, nb: tete), \
                mock.patch.object(r, "des_24h", lambda d: large), \
                mock.patch.object(r, "meilleure_photo", lambda it, dest: dest), mock.patch.object(r, "donnees_image", lambda it: {}), \
                mock.patch.object(r.a, "proche", lambda *_: False):
            images = r.generer_images({"genere_le": "2026-12-24", "jours": {}}, lambda d, f, p: f.write_bytes(b"x"), {}, "midi")
        self.assertEqual([it["id"] for _, it, _ in images], ["f5", "f1", "f2"])

    def test_une_erreur_de_generation_ne_bloque_pas_les_autres(self):
        def casse(donnees, sortie, photo=None):
            if donnees["title"] == "Un":
                raise RuntimeError("Chromium absent")
            sortie.write_bytes(b"PNG")
        imgs = r.generer_images(self.donnees, casse)
        self.assertEqual([it["id"] for _, it, _ in imgs], ["b"])

    def test_date_d_entree_figee_et_flux_avec_enclosure(self):
        imgs = r.generer_images(self.donnees, self.faux)
        t1 = dt.datetime(2026, 12, 12, 8, 0, tzinfo=dt.timezone.utc)
        etat = r.mettre_a_jour_etat({}, imgs, t1)
        etat = r.mettre_a_jour_etat(etat, imgs, t1 + dt.timedelta(hours=5))
        self.assertTrue(all(e["vu"] == t1.isoformat() for e in etat.values()))
        xml = r.rendre_flux(etat, {"a": item("a", "Un"), "b": item("b", "Deux")})
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn('type="image/jpeg"', xml)
        self.assertIn("assets/social/actualite/2026-12-12-a.jpg", xml)

    def test_le_flux_ne_garde_que_les_entrees_du_jour(self):
        imgs = r.generer_images(self.donnees, self.faux)
        etat = {}
        hier = dt.datetime(2026, 12, 12, 17, 0, tzinfo=dt.timezone.utc)
        for k, (jour, it, f) in enumerate(imgs):
            r.mettre_a_jour_etat(etat, [(jour, it, f)], hier + dt.timedelta(hours=14 * k))    # la 2e entre le lendemain à 7 h
        par_id = {"a": item("a", "Un"), "b": item("b", "Deux")}
        xml = r.rendre_flux(etat, par_id, "2026-12-13")
        self.assertEqual(xml.count("<item>"), 1)
        self.assertIn("<title>Deux</title>", xml)
        self.assertNotIn("<title>Un</title>", xml)
        self.assertEqual(r.rendre_flux(etat, par_id).count("<item>"), 2)    # sans jour : tout, comme avant

    def test_les_plus_recentes_en_premier(self):
        imgs = r.generer_images(self.donnees, self.faux)
        etat = {}
        for k, (jour, it, f) in enumerate(imgs):
            r.mettre_a_jour_etat(etat, [(jour, it, f)], dt.datetime(2026, 12, 12, 8 + k, tzinfo=dt.timezone.utc))
        xml = r.rendre_flux(etat, {"a": item("a", "Un"), "b": item("b", "Deux")})
        self.assertLess(xml.index("<title>Deux</title>"), xml.index("<title>Un</title>"))

    def test_une_actualite_renommee_reste_dans_le_flux(self):
        """12-13 décembre : la page a renommé des actualités après la création de leurs images ; les entrées ne disparaissent plus."""
        imgs = r.generer_images(self.donnees, self.faux)
        etat = r.mettre_a_jour_etat({}, imgs, dt.datetime(2026, 12, 12, 8, tzinfo=dt.timezone.utc))
        xml = r.rendre_flux(etat, {})          # plus aucune actualité sous les anciens identifiants
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn("<title>Un</title>", xml)

    t8 = dt.datetime(2026, 12, 13, 7, 10, tzinfo=dt.timezone.utc)          # passage de 8 h : l'édition (6 h 02) a 2 h

    def test_une_edition_deja_publiee_depuis_plus_de_5_h_n_est_pas_remise_dans_le_flux(self):
        t13 = dt.datetime(2026, 12, 13, 12, 10, tzinfo=dt.timezone.utc)      # passage de 13 h : 7 h
        self.assertIsNone(r.ajouter_edition({}, "2026-12-13", self.faux, self._feed_edition(), quand=t13))

    def _feed_edition(self, jour="2026-12-13"):
        f = self.tmp / "feed-edition.xml"
        f.write_text(f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>
<item><title>À qui appartient la performance d'un athlète ?</title><link>https://lesscenarios.fr/archives/{jour}.html</link>
<guid isPermaLink="false">scenario-{jour}</guid><pubDate>Sun, 13 Dec 2026 06:02:02 +0100</pubDate>
<comments>Qui possède la performance d'un athlète ?</comments></item></channel></rss>""", encoding="utf-8")
        return f

    def test_l_edition_du_jour_entre_une_fois_dans_le_flux_avant_les_actualites(self):
        feed = self._feed_edition()
        etat, ancien = {}, r.IMAGES_EDITION
        r.IMAGES_EDITION = self.tmp / "aucune"
        self.addCleanup(setattr, r, "IMAGES_EDITION", ancien)
        f = r.ajouter_edition(etat, "2026-12-13", self.faux, feed, quand=self.t8)
        self.assertEqual(f.name, "2026-12-13-scenario-du-jour.jpg")
        self.assertEqual(self.appels[-1][0], "À qui appartient la performance d'un athlète ?")
        self.assertIsNone(r.ajouter_edition(etat, "2026-12-13", self.faux, feed, quand=self.t8))          # une seule fois
        imgs = r.generer_images(self.donnees, self.faux)
        etat = r.mettre_a_jour_etat(etat, imgs, dt.datetime(2026, 12, 13, 7, tzinfo=dt.timezone.utc))
        self.assertEqual(etat[f.name]["vu"], "2026-12-13T06:02:02+01:00")           # l'heure de sa publication : plus ancienne que les actualités
        xml = r.rendre_flux(etat, {})
        self.assertIn("<category>Scénario du jour</category>", xml)
        self.assertIn("Laquelle de ces trois suites", xml)

    def test_une_edition_d_un_autre_jour_n_est_pas_ajoutee(self):
        self.assertIsNone(r.ajouter_edition({}, "2026-12-14", self.faux, self._feed_edition("2026-12-13")))
        self.assertIsNone(r.ajouter_edition({}, "2026-12-13", self.faux, self.tmp / "absent.xml"))

    def test_aucune_reclame_sous_une_actualite(self):
        imgs = r.generer_images(self.donnees, self.faux)
        etat = r.mettre_a_jour_etat({}, imgs, dt.datetime(2026, 12, 12, 8, tzinfo=dt.timezone.utc))
        r.ajouter_edition(etat, "2026-12-13", self.faux, self._feed_edition(), quand=self.t8)
        xml = r.rendre_flux(etat, {})
        self.assertNotIn("Chaque jour, ", xml)
        self.assertNotIn("Toute l’actualité", xml)


    def _publie(self, jour, titre, i="x"):
        return {"id": i, "jour": jour, "vu": f"{jour}T07:00:00+00:00", "creneau": "matin", "titre": titre, "texte": "", "categorie": "International", "lien": "", "urls": []}

    def test_un_sujet_deja_publie_sous_un_autre_titre_n_est_pas_republie(self):
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("nouvelle", "Israël : le nouveau Premier ministre Eisenkot approuve une commission d'enquête sur le 7 Octobre", n=4),
                                               item("autre", "Un séisme fait des dizaines de morts en Chine", n=4)]
        etat = {"a.jpg": self._publie("2026-12-14", "Gadi Eisenkot va lancer une commission d'enquête sur le 7-Octobre")}
        self.assertEqual([it["id"] for it in r.candidates(self.donnees, etat)], ["autre"])

    def test_une_seule_regle_le_modele_dit_ce_qui_est_un_fait_nouveau(self):
        """29 décembre 2026 : la comparaison de mots bloquait la rupture entre Cuba et les États-Unis ; le modèle lit les textes et décide."""
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("reaction", "Le Royaume-Uni refuse de soutenir les frappes américaines sur Cuba", n=5),
                                               item("rupture", "Cuba rompt ses relations avec les États-Unis après les frappes", n=4),
                                               item("seisme", "Un séisme fait des dizaines de morts en Chine", n=4)]
        etat = {"a.jpg": self._publie("2026-12-14", "Les États-Unis mènent des frappes sur Cuba")}
        lus = []
        def appel(prompt):
            lus.append(prompt)
            num = {t: int(l.split(".")[0]) for l in prompt.split("CANDIDATES")[-1].splitlines() for t in ("Royaume", "rompt", "séisme") if t in l}
            return {"avis": [{"n": num["Royaume"], "avis": "repetition"}, {"n": num["rompt"], "avis": "nouveau"}, {"n": num["séisme"], "avis": "nouveau"}],
                    "ordre": [num["séisme"], num["rompt"]]}
        self.assertEqual([it["id"] for it in r.candidates(self.donnees, etat, appel)], ["seisme", "rupture"])
        self.assertIn("Les États-Unis mènent des frappes sur Cuba", lus[0])

        def panne(prompt):
            raise OSError("service indisponible")
        self.assertEqual([it["id"] for it in r.candidates(self.donnees, etat, panne)], ["seisme"])      # secours : les réseaux ne s'arrêtent pas

    def test_la_question_n_est_posee_qu_une_fois_par_passage(self):
        """29 décembre 2026 : posée deux fois, la seconde réponse a laissé passer une bousculade déjà racontée la veille."""
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("a", "Une bousculade fait 21 morts au Cameroun", n=4), item("b", "Un séisme fait des dizaines de morts en Chine", n=4)]
        demandes = []

        def appel(prompt):
            demandes.append(prompt)
            return {"avis": [{"n": 1, "avis": "nouveau" if len(demandes) > 1 else "repetition"}, {"n": 2, "avis": "nouveau"}], "ordre": [2, 1]}
        with mock.patch.dict(r.os.environ, {"OPENROUTER_API_KEY": "x"}), mock.patch.dict(r._juge, clear=True), \
                mock.patch.object(r.a, "_appel_modele", return_value=appel):
            self.assertEqual([[it["id"] for it in r.candidates(self.donnees, {})] for _ in range(2)], [["b"], ["b"]])
        self.assertEqual(len(demandes), 1)

    def test_un_sujet_publie_il_y_a_plus_de_trois_jours_peut_revenir(self):
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("nouvelle", "Israël : le nouveau Premier ministre Eisenkot approuve une commission d'enquête sur le 7 Octobre", n=4)]
        etat = {"a.jpg": self._publie("2026-12-10", "Gadi Eisenkot va lancer une commission d'enquête sur le 7-Octobre")}
        self.assertEqual([it["id"] for it in r.candidates(self.donnees, etat)], ["nouvelle"])

    def test_deux_actualites_voisines_du_meme_lot_ne_passent_pas_ensemble(self):
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("a", "Gadi Eisenkot va lancer une commission d'enquête sur le 7-Octobre", n=4),
                                               item("b", "Israël : le nouveau Premier ministre Eisenkot approuve une commission d'enquête sur le 7 Octobre", n=4),
                                               item("c", "Un séisme fait des dizaines de morts en Chine", n=4)]
        self.assertEqual([it["id"] for it in r.candidates(self.donnees, {})], ["a", "c"])

    def test_l_edition_du_jour_compte_parmi_les_titres_deja_publies(self):
        self.donnees["genere_le"] = "2026-12-14"
        self.donnees["jours"]["2026-12-12"] = [item("a", "Israël : Netanyahu peut-il renverser Eisenkot ?", n=4)]
        etat = {"e.jpg": self._publie("2026-12-14", "Israël : Netanyahu peut-il renverser Eisenkot ?", "edition-2026-12-14")}
        self.assertEqual(r.candidates(self.donnees, etat), [])

    soir = dt.datetime(2026, 12, 15, 17, 5, tzinfo=dt.timezone.utc)         # passage de 18 h (Paris)

    def test_pub_spotify_une_fois_par_mois_au_passage_du_soir(self):
        etat = {}
        self.assertIsNone(r.ajouter_pub_spotify(etat, self.soir, "matin", self.faux))          # pas le matin
        self.assertIsNone(r.ajouter_pub_spotify(etat, self.soir, "midi", self.faux))           # ni à midi
        f = r.ajouter_pub_spotify(etat, self.soir, "soir", self.faux)
        self.assertEqual(f.name, "2026-12-15-ecoutez-scenario-spotify.jpg")
        self.assertEqual(self.appels[-1], ("Écoutez Scénario sur Spotify", r.PHOTO_PUB))      # photo libre de droits en fond
        self.assertEqual(etat[f.name]["id"], "spotify-2026-12")
        self.assertIsNone(r.ajouter_pub_spotify(etat, self.soir + dt.timedelta(days=3), "soir", self.faux))      # déjà faite ce mois-ci
        janvier = dt.datetime(2027, 1, 4, 17, 5, tzinfo=dt.timezone.utc)
        self.assertEqual(r.ajouter_pub_spotify(etat, janvier, "soir", self.faux).name, "2027-01-04-ecoutez-scenario-spotify.jpg")

    def test_pub_spotify_dans_le_flux_avec_son_lien_et_sans_mention_actualites(self):
        etat = {}
        r.ajouter_pub_spotify(etat, self.soir, "soir", self.faux)
        xml = r.rendre_flux(etat, {}, "2026-12-15")
        self.assertIn("<category>Le podcast</category>", xml)
        self.assertIn("<link>https://open.spotify.com/show/1eycE00I2egdNO50oqeDFQ</link>", xml)
        self.assertEqual(xml.count("open.spotify.com"), 1)          # le lien n'est dit qu'une fois : Make ajoute « Lire : lien » sur Facebook
        self.assertNotIn("Toute l’actualité", xml)
        self.assertNotIn("<item>", r.rendre_flux(etat, {}, "2026-12-16"))          # le flux ne garde que les entrées du jour

    def test_annonce_une_fois_le_jour_prevu_sans_prendre_de_place(self):
        an = r.ANNONCES[0]
        jour = dt.datetime.fromisoformat(an["jour"] + "T06:04:00+00:00")
        etat = {}
        self.assertEqual(r.ajouter_annonces(etat, jour), [])                                  # sans image faite, rien n'est ajouté
        r.DOSSIER.mkdir(parents=True, exist_ok=True)
        (r.DOSSIER / an["fichier"]).write_bytes(b"JPG")
        self.assertEqual(r.ajouter_annonces(etat, jour - dt.timedelta(days=1)), [])          # pas avant le jour prévu
        self.assertEqual([f.name for f in r.ajouter_annonces(etat, jour)], [an["fichier"]])
        self.assertEqual(r.ajouter_annonces(etat, jour), [])                                  # une seule fois
        xml = r.rendre_flux(etat, {}, an["jour"])
        self.assertIn("<category>Nouveauté</category>", xml)
        self.assertEqual(r.places(etat, an["jour"], "matin"), r.NB_PAR_CRENEAU["matin"])

    def test_meteo_du_soir_en_carrousel_sauf_le_dimanche(self):
        soir = dt.datetime(2026, 12, 24, 17, 5, tzinfo=dt.timezone.utc)          # jeudi, 18 h 05 à Paris
        r.DOSSIER_METEO.mkdir(parents=True)
        for n in (1, 2, 3):
            (r.DOSSIER_METEO / f"2026-12-24-{n}.jpg").write_bytes(b"x")
        r.METEO_JSON.write_text(json.dumps({"date": "2026-12-24", "titre": "La météo de l’actu", "texte": "France 5°.", "titres": []}))
        etat = {}
        self.assertIsNone(r.ajouter_meteo(etat, soir, "midi"))
        self.assertIsNone(r.ajouter_meteo(etat, soir + dt.timedelta(days=3), "soir"))    # dimanche
        self.assertEqual(r.ajouter_meteo(etat, soir, "soir").name, "2026-12-24-meteo.jpg")
        self.assertIsNone(r.ajouter_meteo(etat, soir, "soir"))                           # une seule fois
        self.assertEqual(r.places(etat, "2026-12-24", "soir"), r.NB_PAR_CRENEAU["soir"])  # la météo s'ajoute aux actualités
        car = json.loads(r.CARROUSEL_JSON.read_text())
        self.assertEqual(car["date"], "2026-12-24")
        self.assertEqual(len(car["files"]), 3)
        self.assertTrue(car["photos"][0]["url"].endswith("assets/social/meteo/2026-12-24-1.jpg"))

    def test_carrousel_du_dimanche_premier_du_soir_et_prend_une_place(self):
        soir = dt.datetime(2026, 12, 20, 17, 10, tzinfo=dt.timezone.utc)        # 18 h 10 à Paris
        etat = {}
        self.assertIsNone(r.ajouter_carrousel(etat, soir, "soir"))                  # pas de carrousel.json
        r.CARROUSEL_JSON.write_text(json.dumps({"date": "2026-12-20", "titres": list("abcdefgh"),
                                                "legende": "On rembobine\u00a0: les 8 actus. Lien en bio"}), encoding="utf-8")
        self.assertIsNone(r.ajouter_carrousel(etat, soir, "soir"))                  # pas encore d'images
        (r.DOSSIER_CARROUSEL / "2026-12-20").mkdir(parents=True)
        (r.DOSSIER_CARROUSEL / "2026-12-20" / "00-couverture.jpg").write_bytes(b"JPG")
        self.assertIsNone(r.ajouter_carrousel(etat, soir, "midi"))                  # seulement au passage du soir
        self.assertIsNone(r.ajouter_carrousel(etat, soir + dt.timedelta(days=1), "soir"))   # carrousel.json d'un autre jour
        f = r.ajouter_carrousel(etat, soir, "soir")
        self.assertEqual(f.name, "2026-12-20-carrousel.jpg")
        self.assertIsNone(r.ajouter_carrousel(etat, soir, "soir"))                  # une seule fois
        self.assertEqual(r.places(etat, "2026-12-20", "soir"), r.NB_PAR_CRENEAU["soir"] - 1)
        etat["autre.jpg"] = {"id": "x", "jour": "2026-12-20", "vu": soir.isoformat(), "creneau": "soir", "titre": "T", "texte": "",
                             "categorie": "Économie", "lien": ""}
        (r.DOSSIER / "autre.jpg").write_bytes(b"JPG")
        xml = r.rendre_flux(etat, {}, "2026-12-20")
        self.assertLess(xml.index("autre.jpg"), xml.index("2026-12-20-carrousel.jpg"))   # plus ancien : Make le prend en premier
        self.assertIn("<category>Carrousel</category>", xml)
        self.assertIn("On rembobine\u00a0: les 8 actus de la semaine", xml)
        self.assertNotIn("Lien en bio", xml)

    def test_pub_spotify_ne_prend_la_place_d_aucune_actualite(self):
        etat = {}
        r.ajouter_pub_spotify(etat, self.soir, "soir", self.faux)
        self.assertEqual(r.places(etat, "2026-12-15", "soir"), r.NB_PAR_CRENEAU["soir"])

    def test_pub_spotify_image_non_produite_reessayee_au_passage_suivant(self):
        def casse(*a_, **k):
            raise RuntimeError("Chromium")
        etat = {}
        self.assertIsNone(r.ajouter_pub_spotify(etat, self.soir, "soir", casse))
        self.assertEqual(etat, {})
        self.assertIsNotNone(r.ajouter_pub_spotify(etat, self.soir, "soir", self.faux))


class LieuTest(unittest.TestCase):
    def test_lieu_cite_dans_le_titre(self):
        self.assertEqual(r.lieu_de({"titre_fr": "Serbie : le bilan des explosions monte à 13 morts"}), "Serbie")
        self.assertEqual(r.lieu_de({"titre_fr": "La Corée du Nord tire des missiles balistiques"}), "Corée du Nord")

    def test_le_premier_lieu_cite_l_emporte(self):
        self.assertEqual(r.lieu_de({"titre_fr": "Macron insiste auprès de Trump sur le soutien à l'Ukraine"}), "États-Unis")
        self.assertEqual(r.lieu_de({"titre_fr": "Le Vietnam dévoile un projet de tour Trump à Hanoï"}), "Vietnam")

    def test_sans_lieu_rien(self):
        self.assertEqual(r.lieu_de({"titre_fr": "Un accord surprise", "theme": "Proche-Orient"}), "")

    def test_etiquette_theme_durable_avant_le_lieu(self):
        self.assertEqual(r.etiquette_de({"titre_fr": "Eisenkot reçu à Mar-a-Lago", "theme": "Proche-Orient"}), "Proche-Orient")

    def test_etiquette_fait_isole_garde_son_lieu(self):
        self.assertEqual(r.etiquette_de({"titre_fr": "Explosion en Serbie", "theme": "Explosion en Serbie"}), "Serbie")

    def test_etiquette_theme_trop_large_ecarte(self):
        self.assertEqual(r.etiquette_de({"titre_fr": "Un séisme fait 62 morts en Chine", "theme": "Climat et météo"}), "Chine")
        self.assertEqual(r.etiquette_de({"titre_fr": "Un accord surprise", "theme": "Climat et météo"}), "")

    def test_l_etiquette_doree_dit_la_zone_et_le_domaine(self):
        it = item("x", "Serbie : explosion dans une usine")
        self.assertEqual((r.donnees_image(it)["tag"], r.donnees_image(it)["rubrique"]), ("Monde", "L'actualité"))
        it["domaine"], it["zone"] = "sport", "france"
        self.assertEqual((r.donnees_image(it)["tag"], r.donnees_image(it)["rubrique"]), ("France · Sport", "L'actualité"))


class ImageActualiteTest(unittest.TestCase):
    def test_l_etiquette_ne_depend_pas_du_theme(self):
        it = item("x", "Google lance son agent Gemini gratuit")
        it["domaine"], it["theme"] = "sciences-environnement", "Intelligence artificielle"
        self.assertEqual(r.donnees_image(it)["tag"], "Monde · Sciences")

    def test_l_etiquette_ne_depend_pas_du_pays(self):
        it = item("x", "La Banque du Japon relève ses taux à leur plus haut niveau depuis 31 ans")
        it["domaine"], it["theme"] = "economie-entreprises", ""
        self.assertEqual((r.donnees_image(it)["tag"], r.donnees_image(it)["rubrique"]), ("Monde · Économie", "L'actualité"))
        it["titre_fr"] = "La Banque centrale européenne relève ses taux"        # aucun pays : l'étiquette reste
        self.assertEqual(r.donnees_image(it)["tag"], "Monde · Économie")
        self.assertEqual(r.lieu_de({"titre_fr": "Tchad : 56 soldats tués"}), "Tchad")
        self.assertEqual(r.lieu_de({"titre_fr": "Le Nigeria vote"}), "Nigeria")

    def test_titre_et_phrase_d_explication(self):
        it = item("x", "Le gouvernement israélien est marqué par l'attaque du 7 octobre, selon plusieurs médias")
        it["en_clair"] = "Le nouveau gouvernement est façonné par l'attaque. L'Union européenne veut relancer ses relations."
        d = r.donnees_image(it)
        self.assertEqual((d["style"], d["title"]), ("actu", it["titre_fr"]))
        self.assertEqual(d["resume"], it["en_clair"])

    def test_le_titre_de_l_image_est_celui_de_la_page(self):
        self.assertEqual(r.donnees_image(item("a"))["title"], TITRES["a"])

    def test_resume_long_reduit_a_la_premiere_phrase(self):
        it = item("x")
        premiere = "Le Sénat adopte le budget après un long débat."
        it["en_clair"] = premiere + " " + "Cela change beaucoup de choses pour les ménages et les entreprises du pays. " * 3
        self.assertEqual(r.resume_de(it), premiere)

    def test_une_phrase_n_est_jamais_coupee(self):
        it = item("x")
        phrase = ("Une étude montre que des crédits d'impôt plus généreux pour les travailleurs à bas revenus ne sont pas liés à une "
                  "augmentation de la consommation d'alcool.")
        it["en_clair"] = phrase + " Une seconde phrase."
        self.assertEqual(r.resume_de(it), phrase)          # coupée avant « d'alcool », elle disait autre chose
        it["en_clair"] = "Une phrase interminable " + "sans aucune articulation possible " * 9
        self.assertEqual(r.resume_de(it), "")

    def test_la_photo_vient_de_l_article_le_plus_proche_du_titre(self):
        it = item("x", "Israël : la coalition de Gadi Eisenkot marquée par le 7 octobre")
        it["image"], it["image_source"] = "https://x.fr/europe.jpg", "Le Monde"
        it["liens"] = [
            {"source": "Le Monde", "url": "https://lm/a", "titre": "L'UE est prête à relancer les relations avec Israël, affirme la présidente de la Commission, après l'investiture de Gadi Eisenkot"},
            {"source": "L'Express", "url": "https://ex/b", "titre": "Israël : le tournant diplomatique de Gadi Eisenkot et sa coalition"},
        ]
        self.assertEqual(r.liens_par_proximite(it)[0]["source"], "L'Express")
        self.assertEqual(r.photo_de(it, lire=lambda u: "https://ex/photo.jpg"), "https://ex/photo.jpg")
        self.assertEqual(it["image_source"], "L'Express")

    def test_sans_photo_lisible_on_garde_la_photo_de_la_page(self):
        it = item("x", "Israël : la coalition de Gadi Eisenkot marquée par le 7 octobre")
        it["image"], it["image_source"] = "https://x.fr/europe.jpg", "Le Monde"
        it["liens"] = [{"source": "L'Express", "url": "https://ex/b", "titre": "Israël : la coalition de Gadi Eisenkot"}]
        self.assertEqual(r.photo_de(it, lire=lambda u: None), "https://x.fr/europe.jpg")


class RisqueTest(unittest.TestCase):
    def avec(self, sens, force=2):
        it = item("x", "Un titre quelconque pour le test")
        it["climat"] = {"sens": sens, "importance": 50}
        if force:
            it["climat"]["force"] = force
        return it

    def test_le_point_suit_le_sens_et_la_force_du_modele(self):
        import climat
        self.assertEqual([climat.position_risque(self.avec("off", f)) for f in (1, 2, 3)], [50, 30, 10])
        self.assertEqual([climat.position_risque(self.avec("on", f)) for f in (1, 2, 3)], [50, 70, 90])

    def test_ni_bande_ni_risk_on_sur_les_reseaux(self):
        it = self.avec("on", 3)
        self.assertNotIn("risque", r.donnees_image(it))
        self.assertNotIn("isk o", r.fiche_de(it)["texte"])

    def test_sans_climat_pas_de_position(self):
        import climat
        self.assertIsNone(climat.position_risque(item("x")))


class ForceClimatTest(unittest.TestCase):
    def test_le_modele_donne_sens_et_force_et_le_sens_deja_connu_ne_change_pas(self):
        import climat
        a = {"id": "a", "titre": "Un accord de paix est signé", "titre_fr": "Un accord de paix est signé", "en_clair": "Résumé."}
        b = {"id": "b", "titre": "Une guerre éclate", "titre_fr": "Une guerre éclate", "en_clair": "Résumé."}
        cache = {"b": {"empreinte": climat._empreinte(b), "sens": "off", "v": climat.VERSION_AVIS}}      # sens connu, force absente
        appel = lambda prompt: {"items": [{"id": "a", "sens": "on", "force": 3}, {"id": "b", "sens": "on", "force": 2}]}
        self.assertEqual(climat.trancher([b, a], cache, appel, journal=lambda *_: None), 2)
        self.assertEqual((cache["a"]["sens"], cache["a"]["force"]), ("on", 3))
        self.assertEqual((cache["b"]["sens"], cache["b"]["force"]), ("off", 2))       # le sens de la page n'a pas bougé
        fiches = [a, b]
        climat.classer(fiches, cache)
        self.assertEqual(climat.position_risque(a), 90)
        self.assertEqual(climat.position_risque(b), 30)

    def test_la_force_n_est_demandee_qu_une_fois(self):
        import climat
        a = {"id": "a", "titre": "Un accord est signé", "titre_fr": "Un accord est signé", "en_clair": "Résumé."}
        cache = {"a": {"empreinte": climat._empreinte(a), "sens": "on", "v": climat.VERSION_AVIS}}
        appels = []
        def appel(prompt):
            appels.append(1)
            return {"items": [{"id": "a", "sens": "on"}]}        # le modèle ne donne pas de force
        climat.trancher([a], cache, appel, journal=lambda *_: None)
        climat.trancher([a], cache, appel, journal=lambda *_: None)
        self.assertEqual(len(appels), 1)

    def test_force_invalide_ignoree(self):
        import climat
        self.assertIsNone(climat._force("5"))
        self.assertIsNone(climat._force(None))
        self.assertEqual(climat._force("2"), 2)


class DecesTest(unittest.TestCase):
    def test_format_deces(self):
        it = {"id": "x", "domaine": "international", "titre": "Jean Dupont est mort",
              "titre_fr": "Le cinéaste Jean Dupont est mort à 96 ans"}
        self.assertTrue(r.donnees_image(it)["deces"])


class AnneesDecesTest(unittest.TestCase):
    IT = {"titre": "Le cinéaste Jean Dupont est mort à 96 ans"}

    def test_date_coherente_avec_l_age(self):
        self.assertEqual(r.annees_de(self.IT, "2026-12-23", lambda p: {"naissance": "1930-05-31"}), "1930 – 2026")

    def test_date_refusee_si_l_age_ne_colle_pas_ou_inconnue(self):
        for reponse in ({"naissance": "1929-05-31"}, {"naissance": None}, {}):
            self.assertEqual(r.annees_de(self.IT, "2026-12-23", lambda p: reponse), "")


class MeilleurePhotoTest(unittest.TestCase):
    def test_une_photo_trop_petite_laisse_la_place_a_une_plus_grande_et_le_credit_suit(self):
        import tempfile
        from PIL import Image
        tailles = {"https://a.fr/p.jpg": (600, 340), "https://b.fr/g.jpg": (1500, 1200)}

        def telecharger(url, dest):
            Image.new("RGB", tailles[url]).save(dest, "JPEG")
            return dest
        it = {"titre": "Titre du sujet", "image": "https://a.fr/p.jpg", "image_source": "A",
              "liens": [{"source": "A", "url": "https://a.fr/1", "titre": "Titre du sujet"},
                        {"source": "B", "url": "https://b.fr/1", "titre": "Titre du sujet"}]}
        with tempfile.TemporaryDirectory() as d:
            r.meilleure_photo(it, Path(d) / "x.photo", telecharger, lambda u: "https://b.fr/g.jpg" if "b.fr" in u else "https://a.fr/p.jpg")
        self.assertEqual((it["image"], it["image_source"]), ("https://b.fr/g.jpg", "B"))

    def test_une_photo_trop_sombre_laisse_la_place_a_une_plus_claire(self):
        import tempfile
        from PIL import Image

        def choisir(autre):
            gris = {"https://a.fr/p.jpg": 40, "https://b.fr/g.jpg": autre}

            def telecharger(url, dest):
                Image.new("L", (1500, 1200), gris[url]).save(dest, "JPEG")
                return dest
            it = {"titre": "Titre du sujet", "image": "https://a.fr/p.jpg", "image_source": "A",
                  "liens": [{"source": "A", "url": "https://a.fr/1", "titre": "Titre du sujet"},
                            {"source": "B", "url": "https://b.fr/1", "titre": "Titre du sujet"}]}
            with tempfile.TemporaryDirectory() as d:
                photo = r.meilleure_photo(it, Path(d) / "x.photo", telecharger, lambda u: "https://b.fr/g.jpg" if "b.fr" in u else "https://a.fr/p.jpg")
            return bool(photo), it["image_source"]
        self.assertEqual(choisir(150), (True, "B"))
        self.assertEqual(choisir(45), (True, "A"))      # aucune meilleure photo : l'actualité garde la sienne

    def test_une_photo_avec_le_titre_d_un_media_n_est_jamais_prise(self):
        import tempfile
        from unittest import mock
        from PIL import Image

        def telecharger(url, dest):
            Image.new("L", (1500, 1200), 150 if "a.fr" in url else 200).save(dest, "JPEG")
            return dest

        def choisir(incruste):
            it = {"titre": "Titre du sujet", "image": "https://a.fr/p.jpg", "image_source": "A",
                  "liens": [{"source": "A", "url": "https://a.fr/1", "titre": "Titre du sujet"}, {"source": "B", "url": "https://b.fr/1", "titre": "Titre du sujet"}]}
            with tempfile.TemporaryDirectory() as d, mock.patch("point_focal.texte_incruste", incruste):
                photo = r.meilleure_photo(it, Path(d) / "x.photo", telecharger, lambda u: "https://b.fr/g.jpg" if "b.fr" in u else "https://a.fr/p.jpg")
            return bool(photo), it["image_source"]
        self.assertEqual(choisir(lambda f: Image.open(f).getpixel((5, 5)) < 175), (True, "B"))
        self.assertFalse(choisir(lambda f: True)[0])      # aucune photo propre : l'actualité laisse sa place

    def test_jamais_de_scene_dure_pour_une_nouvelle_rassurante(self):
        from unittest import mock
        bonne = {"climat": {"sens": "on", "force": 3}, "domaine": "international"}
        dure = {"climat": {"sens": "off", "force": 3}, "domaine": "international"}
        with mock.patch("point_focal.texte_incruste", lambda f: False), mock.patch("point_focal.scene_dure", lambda f: True):
            self.assertTrue(r.photo_refusee(bonne)("x"))
            self.assertFalse(r.photo_refusee(dure)("x"))

    def test_pas_de_portrait_pour_des_morts(self):
        """26 décembre 2026 : un homme politique illustrait l'explosion d'une mine en Inde."""
        import tempfile
        from unittest import mock
        from PIL import Image
        import point_focal
        with tempfile.TemporaryDirectory() as t, mock.patch.object(point_focal, "texte_incruste", lambda p: False), mock.patch.object(point_focal, "visage", lambda im, part=12: (50, 40)):
            f = r.Path(t) / "p.jpg"
            Image.new("RGB", (90, 60)).save(f)
            self.assertTrue(r.photo_refusee({"titre_fr": "Inde : une explosion dans une mine tue huit personnes"})(f))
            self.assertFalse(r.photo_refusee({"titre_fr": "Inde : le chef de l'opposition appelle à la grève"})(f))

    def test_une_scene_de_nuit_lisible_n_est_pas_trop_sombre(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("L", (1500, 1000), 15)
            im.paste(200, (0, 0, 300, 1000))
            im.save(Path(d) / "nuit.jpg")
            self.assertFalse(r.trop_sombre(Path(d) / "nuit.jpg"))


class HommageUneSeulePersonneTest(unittest.TestCase):
    def test_pour_un_deces_une_photo_a_deux_est_refusee(self):
        import tempfile
        from PIL import Image
        tailles = {"https://a.fr/duo.jpg": (1500, 1200), "https://b.fr/seul.jpg": (900, 700)}
        vu = {}

        def telecharger(url, dest):
            Image.new("RGB", tailles[url]).save(dest, "JPEG")
            vu[str(dest)] = url
            return dest
        it = {"titre": "Clint Eastwood est mort à 96 ans", "image": "https://a.fr/duo.jpg", "image_source": "A",
              "liens": [{"source": "A", "url": "https://a.fr/1", "titre": "Clint Eastwood est mort à 96 ans"},
                        {"source": "B", "url": "https://b.fr/1", "titre": "Clint Eastwood est mort à 96 ans"}]}
        with tempfile.TemporaryDirectory() as d:
            r.meilleure_photo(it, Path(d) / "x.photo", telecharger, lambda u: "https://b.fr/seul.jpg" if "b.fr" in u else "https://a.fr/duo.jpg",
                              seule=lambda p: "seul" in vu[str(p)])
        self.assertEqual((it["image"], it["image_source"]), ("https://b.fr/seul.jpg", "B"))


class FormatDecesTest(unittest.TestCase):
    def test_un_deces_n_est_ni_un_bilan_ni_un_proces(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
        import generate_actualite_image as g
        self.assertTrue(g.est_deces("Clint Eastwood\nest mort à 96 ans"))
        self.assertTrue(g.est_deces("Mort de Dominique Belpomme, cancérologue"))
        for titre in ("Au moins 31 morts au Pérou", "Mort de Diego Maradona : trois condamnations", "Un enfant de 8 ans est mort"):
            self.assertFalse(g.est_deces(titre), titre)


class DecryptageTest(unittest.TestCase):
    def test_une_seule_entree_par_article_avec_son_image(self):
        import tempfile
        from unittest import mock
        import reseaux as x
        quand = x.dt.datetime(2026, 12, 24, 12, 30, tzinfo=x.dt.timezone.utc)
        article = {"jour": "2026-12-24", "titre": "T", "chapeau": "C", "domaine": "Économie", "credit": "A", "image": "absente.jpg",
                   "chemin": "decryptages/t.html"}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(x, "DOSSIER", x.Path(t)):
            etat, dessiner = {}, lambda d, f, photo: f.write_bytes(b"jpg")
            self.assertTrue(x.ajouter_decryptage(etat, quand, dessiner, [article]))
            self.assertEqual(x.ajouter_decryptage(etat, quand, dessiner, [article]), [])
            self.assertEqual([e["lien"] for e in etat.values()], ["https://lesscenarios.fr/decryptages/t.html"])
            self.assertIn("<category>Décryptage</category>", x.rendre_flux(etat, {}, "2026-12-24"))
            self.assertEqual(x.places(etat, "2026-12-24", "midi"), x.NB_PAR_CRENEAU["midi"])
            second = dict(article, titre="U", chemin="decryptages/u.html")
            veille = dict(article, jour="2026-12-23", chemin="decryptages/v.html")
            self.assertEqual(len(x.ajouter_decryptage(etat, quand, dessiner, [article, second, veille])), 1)
            # Le carrousel : une image par carte, après la couverture ; un article demandé va partout même si l'affaire y est déjà passée.
            faites = []
            pages = dict(article, titre="Z", chemin="decryptages/z.html", demande=True, cartes=[{"titre": f"P{n}", "texte": "T"} for n in range(4)])
            [f] = x.ajouter_decryptage({}, quand, lambda d, g, _p: (faites.append((d, g.name)), g.write_bytes(b"jpg")), [pages])
            self.assertEqual([g for _, g in faites], [f"{f.stem}-{n}.jpg" for n in range(2, 6)] + [f.name])
            self.assertEqual([d["tag"] for d, _ in faites[:4]], ["1/4", "2/4", "3/4", "4/4"])
            self.assertEqual([d["suivant"] for d, _ in faites[:4]], [True, True, True, False])      # la flèche, sauf sur la dernière
            self.assertEqual(len({e["id"] for e in etat.values()}), 2)


if __name__ == "__main__":
    unittest.main()


class TitresEtPrioriteTest(unittest.TestCase):
    def test_les_notes_hautes_passent_avant_les_notes_moyennes(self):
        donnees = {"genere_le": "2026-12-12"}
        etat = {}
        import actualite_diffusion as diff
        lot = [item("a", n=4), item("b", n=5), item("c", n=5), item("d", n=3)]
        ancien = diff.choix_du_jour
        diff.choix_du_jour = lambda d, nb: lot
        try:
            ordre = [it["id"] for it in r.candidates(donnees, etat)]
        finally:
            diff.choix_du_jour = ancien
        self.assertEqual(ordre, ["b", "c", "a"])          # note moyenne : reste sur le site

    def test_seules_partent_les_nouvelles_incontestables(self):
        i = lambda titre, note, medias, dom="international": {"titre": titre, "titre_fr": titre, "note": note, "domaine": dom, "medias": list("ABCDEFGHIJKLMNO")[:medias]}
        self.assertTrue(r.incontestable(i("Le Congrès américain limite les ventes de puces", 5, 2)))
        self.assertTrue(r.incontestable(i("Trêve commerciale entre Pékin et Washington", 4, 8)))
        self.assertFalse(r.incontestable(i("Le roi de Malaisie ordonne aux ministres de rester", 4, 4)))
        self.assertTrue(r.incontestable(i("La France emprunte un montant record", 4, 3)))
        self.assertTrue(r.importante(i("Le roi de Malaisie ordonne aux ministres de rester", 4, 5)))          # Threads : cinq médias
        self.assertFalse(r.importante(i("Le roi de Malaisie ordonne aux ministres de rester", 4, 4)))
        self.assertFalse(r.importante(i("Une enquête anticorruption ouverte au Sénégal", 3, 15)))
        self.assertFalse(r.incontestable(i("Une enquête anticorruption ouverte au Sénégal", 3, 15)))
        self.assertGreater(r.parle_au_public(i("La France rouvre son consulat à Benghazi", 4, 3)), r.parle_au_public(i("Un remaniement en Malaisie", 4, 9)))

    def test_un_intitule_d_emission_n_est_pas_diffuse(self):
        import actualite as a
        for t in ("Journal de 18h du lundi 14 décembre 2026", "Émission du 12 décembre 2026", "Consultation entre parents et professeurs"):
            self.assertTrue(a.hors_actualite(t), t)
        for t in ("Le journal de la Bourse s'effondre à Tokyo", "Émission spéciale après l'attentat de Strasbourg"):
            self.assertFalse(a.hors_actualite(t), t)

    def test_le_titre_d_une_actualite_diffusee_ne_change_plus(self):
        import actualite as a
        gardee = {"id": "x", "titre": "Ancien", "titre_fr": "Ancien titre", "en_clair": "Ancien résumé.", "date": "2026-12-12", "recent": "2026-12-12T08:00"}
        autre = {"id": "y", "titre": "Nouveau", "titre_fr": "Nouveau titre", "en_clair": "Nouveau résumé.", "date": "2026-12-12", "recent": "2026-12-12T12:00"}
        ancien = a.ids_diffuses
        a.ids_diffuses = lambda: {"x"}
        try:
            a._rafraichir_date(gardee, autre)
        finally:
            a.ids_diffuses = ancien
        self.assertEqual((gardee["titre_fr"], gardee["en_clair"]), ("Ancien titre", "Nouveau résumé."))


class CarrouselEditionTest(unittest.TestCase):
    CONTENU = {"enjeu_en_clair": {"lead": "L'Assemblée examine une loi remaniée.", "text": "Le texte change les règles."},
               "cards": {"degrade": {"pct": 15, "h3": "Rejet", "why": ["Blocage."], "france_line": "En France, rien."}, "favorable": {"pct": 45, "h3": "Vote <strong>rapide</strong>", "why": ["Relance."], "france_line": "En France, rien."},
                         "stable": {"pct": 40, "h3": "Report", "why": ["Attente."], "france_line": "En France, rien."}}}

    def avec_contenu(self, contenu):
        import tempfile
        dossier = Path(tempfile.mkdtemp())
        if contenu is not None:
            (dossier / "2026-12-16.content.json").write_text(json.dumps(contenu), encoding="utf-8")
        ancien, r.APERCUS_EDITION = r.APERCUS_EDITION, dossier
        self.addCleanup(setattr, r, "APERCUS_EDITION", ancien)

    REPONSE = {"question_text": "Le texte sera-t-il voté avant juin ?", "reponse": {"mot": "oui", "pct": 85, "raison": "La majorité est acquise."}}
    TEXTES = {"contexte": {"titre": "Un vote attendu", "texte": "Le texte change les règles."}, "savoir": {"titre": "45 voix", "texte": "Il en fallait 40."}, "raison": "Assez de voix."}

    def test_la_premiere_carte_ne_porte_que_la_question_courte(self):
        from unittest import mock
        with mock.patch.object(r.question_accueil, "lire", return_value={"question": "Le texte passera-t-il ?", "echeance": "Avant juin"}):
            d = r.couverture_edition("2026-12-16", "Un long titre", dict(self.CONTENU, **self.REPONSE), "Politique")
            self.assertEqual((d["title"], d["tag"], d["rubrique"], d["suivant"]), ("Le texte passera-t-il ?", "Politique", "Avant juin", True))
            self.assertNotIn("resume", d)
            self.assertEqual(r.couverture_edition("2026-12-16", "Un long titre", self.CONTENU, "")["title"], "Un long titre")      # sans oui ou non : le titre

    def test_l_image_de_la_lettre_est_reprise_sans_etre_refaite(self):
        import tempfile
        from unittest import mock
        from PIL import Image
        with tempfile.TemporaryDirectory() as t, mock.patch.object(r, "DOSSIER", Path(t)), mock.patch.object(r, "IMAGES_EDITION", Path(t)), \
                mock.patch.object(r, "lire_edition", return_value={"jour": "2026-12-16", "titre": "T", "question": "?", "lien": "l", "quand": r.maintenant()}):
            self.avec_contenu(self.CONTENU)
            Image.new("RGB", (20, 25), "red").save(Path(t) / "2026-12-16.png")
            faites = []
            f = r.ajouter_edition({}, "2026-12-16", generer=lambda *x: faites.append(x))
            self.assertEqual((Image.open(f).size, faites), ((20, 25), []))

    def test_l_etiquette_doree_est_la_matiere_de_l_edition(self):
        import tempfile
        dossier = Path(tempfile.mkdtemp())
        (dossier / "2026-12-16.html").write_text('<head><meta name="domain" content="politique-institutions"></head>', encoding="utf-8")
        (dossier / "2026-12-17.html").write_text("<head></head>", encoding="utf-8")
        ancien, r.ARCHIVES_EDITION = r.ARCHIVES_EDITION, dossier
        self.addCleanup(setattr, r, "ARCHIVES_EDITION", ancien)
        self.assertEqual(r.matiere_edition("2026-12-16"), "Politique")
        self.assertEqual(r.matiere_edition("2026-12-17"), "")      # balise absente : pas d'étiquette
        self.assertEqual(r.matiere_edition("2026-12-18"), "")      # page absente : pas d'étiquette

    def test_sans_les_trois_scenarios_une_seule_image_et_la_question(self):
        ed = {"jour": "2026-12-16", "titre": "T", "question": "Une question ?"}
        illisible = {**self.CONTENU, "cards": {**self.CONTENU["cards"], "stable": {"pct": "abc", "h3": "Report"}}}
        for contenu in (None, illisible):
            self.avec_contenu(contenu)
            self.assertEqual(r.images_suivantes_edition(r.contenu_edition(ed["jour"]), {}, {}), [])
            self.assertEqual(r.texte_edition(ed), "Une question ?")

    def test_le_carrousel_contexte_faits_puis_question_et_reponse(self):
        cartes = r.images_suivantes_edition(dict(self.CONTENU, **self.REPONSE), self.TEXTES, {})
        self.assertEqual([(c["tag"], c.get("suivant")) for c in cartes], [("Le contexte", True), ("À savoir", True), ("Notre réponse", None)])      # pas de flèche sur la dernière
        self.assertEqual(cartes[1]["resume"], "Il en fallait 40.")
        self.assertEqual((cartes[2]["title"], cartes[2]["reponse"], cartes[2]["resume"]), ("Le texte sera-t-il voté avant juin ?", "Oui, à 85\u00a0%", "Assez de voix."))
        self.assertEqual(r.images_suivantes_edition(self.CONTENU, self.TEXTES, {}), [])          # sans réponse oui ou non

    def test_le_texte_donne_les_trois_suites_et_finit_par_une_question(self):
        self.avec_contenu(self.CONTENU)
        texte = r.texte_edition({"jour": "2026-12-16", "titre": "T", "question": "?"})
        self.assertIn("45\u00a0%\u00a0: Vote rapide\n40\u00a0%\u00a0: Report\n15\u00a0%\u00a0: Rejet", texte)
        self.assertIn("Laquelle de ces trois suites vous paraît la plus probable\u00a0?", texte)
        self.assertTrue(texte.endswith("Estimations de Scénario."))
        self.avec_contenu(dict(self.CONTENU, **self.REPONSE))
        texte = r.texte_edition({"jour": "2026-12-16", "titre": "T", "question": "?"})
        self.assertTrue(texte.startswith("Le texte sera-t-il voté avant juin ?\n\nNotre réponse\u00a0: oui, à 85\u00a0%. La majorité est acquise."))
        self.assertNotIn("suites possibles", texte)          # les trois scénarios se lisent sur le site
        self.assertNotIn("IA", texte)          # pas sa place sur les réseaux : expliqué dans les mentions légales (propriétaire, 25 décembre 2026)


class PhotoRevueDePresseTest(unittest.TestCase):
    def fiche(self):
        return {"titre": "L'UE impose des sanctions contre les sportifs russes", "titre_fr": "L'UE impose des sanctions contre les sportifs russes",
                "image": "https://img.japantimes/x.jpg", "image_source": "Japan Times",
                "liens": [{"source": "Eurotopics (revue de presse européenne)", "titre": "Débat : UE : des sanctions contre les sportifs russes", "url": "https://eurotopics.net/a"},
                          {"source": "Japan Times", "titre": "EU sanctions Russian sports teams", "url": "https://japantimes.co.jp/a"}]}

    def test_la_photo_d_une_revue_de_presse_n_est_jamais_choisie(self):
        it = self.fiche()
        lus = []
        photo = r.photo_de(it, lire=lambda u: lus.append(u) or "https://eurotopics.net/patineuse.jpg")
        self.assertEqual(lus, [])                                   # son adresse n'est même pas lue
        self.assertEqual(photo, "https://img.japantimes/x.jpg")

    def test_une_vraie_source_plus_proche_reste_choisie(self):
        it = self.fiche()
        it["image_source"] = "Autre"
        it["liens"].append({"source": "Le Monde", "titre": "L'UE impose des sanctions contre les sportifs russes", "url": "https://lemonde.fr/a"})
        r.photo_de(it, lire=lambda u: "https://lemonde.fr/photo.jpg")
        self.assertEqual(it["image_source"], "Le Monde")


class CadrageImageTest(unittest.TestCase):
    """Le style de Scénario (docs/charte-visuelle.md), mesuré dans le navigateur."""
    def mesures(self, cas):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
        import generate_actualite_image as g
        from _chromium import chromium_launch_kwargs
        from PIL import Image
        from playwright.sync_api import sync_playwright
        tmp, sorties = Path(tempfile.mkdtemp()), []
        with sync_playwright() as p:
            nav = p.chromium.launch(**chromium_launch_kwargs())
            vue = nav.new_page(viewport={"width": 1080, "height": 1350})
            for taille, visage, texte in cas:                       # visage : son centre, en %
                Image.new("RGB", taille, "#456").save(tmp / "p.png")
                with unittest.mock.patch.object(g.charte, "foyer", return_value=(*visage, visage[1] - 12, visage[1] + 14)):
                    vue.set_content(g.composer({"title": texte, "resume": texte, "rubrique": "L'actualité", "tag": "Monde · Politique", "style": "actu"}, tmp / "p.png"))
                vue.evaluate("document.fonts.ready.then(() => true)")
                vue.evaluate(g.charte.AJUSTER)
                sorties.append(vue.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect(), i = r('.photo img'), c = r('.photo'), p = r('.pied');
                    return {haut: i.top - c.top, bas: i.bottom - c.bottom, gauche: i.left, droite: i.right, hauteur: i.height, cadre: c.height, libre: r('.photo .tag').top - c.top, texte: r('.res').bottom, bas_pied: p.top, pied: p.bottom, large: document.documentElement.scrollWidth} }"""))
            nav.close()
        return sorties

    def test_la_photo_remplit_son_cadre_et_le_visage_reste_visible(self):
        cas = [((1600, 900), (50, 20), "Titre court"), ((1600, 900), (50, 72), "Titre court"), ((1000, 2000), (50, 60), "Titre court"), ((1600, 900), (20, 40), "Un titre bien plus long que les autres " * 4)]
        for m, (_, visage, texte) in zip(self.mesures(cas), cas):
            self.assertLessEqual(max(m["haut"], m["gauche"]), 0.5)
            self.assertGreaterEqual(min(m["bas"], m["droite"] - 1080), -0.5)                    # jamais de vide autour de la photo
            self.assertLess(m["haut"] + visage[1] / 100 * m["hauteur"], 0.7 * m["cadre"])      # le visage n'est ni coupé en bas…
            self.assertGreater(m["haut"] + visage[1] / 100 * m["hauteur"], 0.1 * m["cadre"])    # …ni en haut
            self.assertGreaterEqual(m["libre"], 490, texte)                                     # un long titre se resserre, la photo garde sa place
            self.assertLessEqual(m["texte"], m["bas_pied"])
            self.assertLess(m["haut"] + visage[1] / 100 * m["hauteur"], m["libre"])             # le titre ne passe pas sur le visage
            self.assertLessEqual(m["pied"], 1351)
            self.assertEqual(m["large"], 1080)


class MatiereEditionTest(unittest.TestCase):
    def test_toutes_les_matieres_des_archives_ont_un_libelle(self):
        """Une matière sans libellé donnait une image sans pavé doré (édition du 17 décembre : « economie » manquait)."""
        import re
        manquantes = set()
        for f in (r.ARCHIVES_EDITION).glob("20*.html"):
            m = re.search(r'<meta name="domain" content="([^"]+)"', f.read_text(encoding="utf-8")[:40000])
            if m and m.group(1) not in r.MATIERES_EDITION:
                manquantes.add(m.group(1))
        self.assertEqual(manquantes, set())

    def test_economie_et_geopolitique(self):
        self.assertEqual(r.MATIERES_EDITION["economie"], "Économie")
        self.assertEqual(r.MATIERES_EDITION["geopolitique"], "Géopolitique")



class TexteUtileTest(unittest.TestCase):
    def test_la_premiere_phrase_ne_repete_pas_le_titre(self):
        titre = "La Fédération française des producteurs de lait accuse les États-Unis de vouloir « rayer » la France aux mille fromages"
        suite = "Son président demande à la Commission européenne de surtaxer les produits américains en riposte."
        self.assertEqual(r.sans_redite(titre, "La Fédération française des producteurs de lait accuse les États-Unis de vouloir « rayer » la France « aux mille fromages ». " + suite), suite)
        utile = "Le ministère de l'Intérieur a suspendu Hesperis, le système de messagerie des téléphones professionnels de ses agents. Une enquête est ouverte."
        self.assertEqual(r.sans_redite("Cyberattaque au ministère de l'Intérieur", utile), utile)
        self.assertEqual(r.sans_redite("Les prix du pétrole chutent", "Les prix du pétrole chutent."), "")      # rien plutôt qu'une redite
        drone = "Un drone russe s'écrase dans le sud-est de la Pologne"
        craintes = "L'incident alimente les craintes que la guerre en Ukraine ne déborde sur le territoire de l'OTAN."
        self.assertEqual(r.sans_redite(drone, "Un drone russe s'est écrasé dans le sud-est de la Pologne, selon les autorités polonaises. " + craintes), craintes)
        ebola = "L'épidémie d'Ebola en République démocratique du Congo a dépassé les 7 000 morts, avec un taux de létalité de 50 %."
        self.assertEqual(r.sans_redite("L'épidémie d'Ebola a fait plus de 7 000 morts en République démocratique du Congo", ebola), ebola)

    def test_etiquette_precise_du_scenario(self):
        from unittest import mock
        with mock.patch.object(r, "matiere_edition", lambda j: "Sciences"):
            contenu = {"enjeu_en_clair": {"lead": "Le piratage des données de milliers de journalistes."}}
            self.assertEqual(r.etiquette_edition("Carte de presse", contenu, "Sciences"), "Cybersécurité")
            self.assertEqual(r.etiquette_edition("Atomes froids", {}, "Sciences"), "Sciences")


