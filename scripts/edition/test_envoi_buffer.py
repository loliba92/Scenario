import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import envoi_buffer as b  # noqa: E402


class FauxBuffer:
    def __init__(self):
        self.partis = []

    def canaux(self):
        return "org", {"facebook": "f", "threads": "t", "instagram": "i"}

    def envoyer_fichier(self, org, fichier):
        return fichier.name

    def programmer(self, canal, reseau, texte, ids, quand, reel=False, story=False):
        self.partis.append((reseau, quand))
        return f"{reseau}-1"

    def supprimer(self, ident):
        self.partis.append(("retrait", ident))


class EnvoiTest(unittest.TestCase):
    MATIN = dt.datetime(2026, 12, 24, 6, 5, tzinfo=dt.timezone.utc)      # 7 h 05 à Paris

    def entree(self, guid, quand):
        image = next(Path(b.ROOT, "assets", "social", "meteo").glob("*.jpg")).relative_to(b.ROOT).as_posix()
        return {"guid": guid, "titre": "Titre", "lien": "https://lesscenarios.fr/x", "texte": "Phrase. " * 100,
                "categorie": "Économie", "quand": quand, "image": b.SITE + image}

    def test_une_repetition_reconnue_apres_coup_quitte_la_file(self):
        envoi = lambda h, etat="x": {"quand": f"2026-12-25T{h}:00:00Z", "reseaux": {"threads": etat}}
        envois = {"reseaux-a": envoi("13"), "reseaux-b": envoi("20"), "reseaux-a#2026-12-25-18h0": envoi("17"), "reseaux-c": envoi("21"),
                  "reseaux-d": envoi("22"), "meteo": envoi("19")}
        fiches = {k: {"id": k} for k in "abcd"}
        affaires = {"a": "a", "b": "a", "c": "c", "d": "c"}
        a_midi = dt.datetime(2026, 12, 25, 12, tzinfo=dt.timezone.utc)
        self.assertEqual(b.devenues_doublons(envois, fiches, affaires, a_midi), ["reseaux-b", "reseaux-d"])
        self.assertEqual(b.devenues_doublons(envois, fiches, affaires, a_midi.replace(hour=21)), ["reseaux-d"])      # déjà partie : on n'y touche plus
        self.assertEqual(b.devenues_doublons(envois, fiches, {}, a_midi), [])
        envois["reseaux-c"]["reseaux"]["threads"] = "retirée"
        self.assertEqual(b.devenues_doublons(envois, fiches, affaires, a_midi), ["reseaux-b"])      # la première a été retirée : l'autre peut partir

    def test_une_heure_chacune_et_jamais_deux_fois(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        liste = [self.entree("a", self.MATIN), self.entree("b", self.MATIN)]
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN), 6)
        self.assertEqual(sorted({q for _, q in faux.partis}), ["2026-12-24T08:00:00Z", "2026-12-24T09:00:00Z"])
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN), 0)

    def test_remplacer_repart_a_la_meme_heure_retirer_ne_repart_pas(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        liste = [self.entree("a", self.MATIN), self.entree("b", self.MATIN)]
        b.envoyer(etat, liste, faux, self.MATIN)
        heure = etat["envois"]["a"]["quand"]
        self.assertEqual(b.retirer(etat, ["a"], faux, self.MATIN, remplacer=True), 3)
        self.assertEqual(b.retirer(etat, ["b", "inconnue"], faux, self.MATIN), 3)
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN), 3)
        self.assertEqual(etat["envois"]["a"]["quand"], heure)
        self.assertEqual(b.retirer(etat, ["a"], faux, self.MATIN + dt.timedelta(hours=9)), 0)      # déjà partie : on n'y touche pas

    def test_facebook_ne_recoit_que_la_premiere_carte_et_le_lien_en_tete(self):
        recus = {}
        class Note(FauxBuffer):
            def programmer(self, canal, reseau, texte, ids, quand, reel=False, story=False):
                if not story:                    # la story qui suit est une autre publication
                    recus[reseau] = (texte, len(ids))
                return "x"
        e = dict(self.entree("a", self.MATIN), categorie=b.EDITION, texte="Enjeu.")
        cartes = [Path(b.ROOT, e["image"].removeprefix(b.SITE))] * 3
        with mock.patch.object(b, "images", return_value=cartes):
            b.envoyer({"depuis": self.MATIN.isoformat()}, [e], Note(), self.MATIN)
        self.assertEqual({r: n for r, (_, n) in recus.items()}, {"facebook": 1, "threads": 3, "instagram": 3})
        self.assertEqual(recus["facebook"][0], "La suite à lire ici\u00a0: https://lesscenarios.fr/x\n\nTitre\n\nEnjeu.")
        self.assertIn("Photos\u00a0: A", b.message(e, "facebook", "A", "", True))

    def test_rien_d_avant_l_activation_ni_apres_la_derniere_heure(self):
        self.assertEqual(b.envoyer({}, [self.entree("a", self.MATIN - dt.timedelta(hours=1))], FauxBuffer(), self.MATIN), 0)
        self.assertIsNone(b.prochaine_heure(dt.datetime(2026, 12, 24, 21, 30, tzinfo=dt.timezone.utc), set()))

    def test_un_reseau_deconnecte_ne_prend_pas_toutes_les_heures(self):
        class Sans(FauxBuffer):
            def canaux(self):
                return "org", {"facebook": "f", "instagram": "i"}
        etat, faux = {"depuis": self.MATIN.isoformat()}, Sans()
        b.envoyer(etat, [self.entree("a", self.MATIN)], faux, self.MATIN)
        heure = etat["envois"]["a"]["quand"]
        self.assertEqual(b.envoyer(etat, [self.entree("a", self.MATIN)], faux, self.MATIN + dt.timedelta(hours=5)), 0)
        self.assertEqual(etat["envois"]["a"]["quand"], heure)
        self.assertIn("threads", etat["erreurs"][0])

    def test_les_actualites_d_instagram_et_facebook_a_heures_fixes(self):
        dix, quinze = (dt.datetime(2026, 12, 24, h, tzinfo=dt.timezone.utc) for h in (9, 14))
        titres = {"a": "Pluies diluviennes à Kinshasa", "b": "Trêve commerciale entre Pékin et Washington", "c": "Séisme majeur au Chili", "d": "Vol de fichiers de journalistes", "e": "Cuba attend une décision américaine"}
        fiches = {k: {"creneau": "matin", "rang": n, "rang_une": n + 1, "sujet": "Chine" if k in "ab" else ""}
                  for n, k in enumerate(titres)}
        fiches["s"] = {"creneau": "edition"}
        liste = [{**self.entree(f"reseaux-{k}", self.MATIN), "titre": t} for k, t in titres.items()]
        liste.append({**self.entree("reseaux-s", self.MATIN), "categorie": b.EDITION, "titre": "Journalistes : que devient le vol de fichiers ?"})
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        b.envoyer(etat, liste, faux, self.MATIN, fiches)
        self.assertEqual([g for g in etat["envois"] if "#2026" in g], ["reseaux-a#2026-12-24-11h15"])       # dès le matin : aucun passage sûr avant midi
        b.envoyer(etat, liste, faux, dix, fiches)
        b.envoyer(etat, liste, faux, quinze, fiches)
        b.envoyer(etat, liste, faux, quinze, fiches)
        choisies = {g: f for g, f in etat["envois"].items() if "#2026" in g}
        self.assertEqual({g.split("#")[0]: f["quand"][11:16] for g, f in choisies.items()}, {"reseaux-a": "10:15", "reseaux-c": "16:30"})      # b : même sujet que a
        self.assertTrue(all(set(f["reseaux"]) == {"facebook", "instagram"} for f in choisies.values()))
        self.assertEqual(sum(r == "instagram" for r, _ in faux.partis), 6)              # le scénario, deux actualités, trois stories

    def test_une_actualite_manquee_est_rattrapee_au_passage_suivant(self):
        """26 décembre 2026 : aucun passage entre 7 h et 13 h, rien n'était parti de la matinée."""
        treize, seize = (dt.datetime(2026, 12, 24, h, 5, tzinfo=dt.timezone.utc) for h in (12, 15))
        liste, fiches = [self.entree("reseaux-a", self.MATIN)], {"a": {"creneau": "matin", "rang": 0, "rang_une": 1}}
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        b.envoyer(etat, liste, faux, treize, fiches)
        fiche = etat["envois"]["reseaux-a#2026-12-24-11h15"]
        self.assertEqual(set(fiche["reseaux"]), {"facebook", "instagram"})
        self.assertGreater(fiche["quand"], "2026-12-24T12:05:00Z")
        self.assertEqual(b.envoyer(etat, liste, faux, treize, fiches), 0)            # une seule fois
        self.assertFalse(b.vitrine({}, liste, fiches, seize) and "11h15" in b.vitrine({}, liste, fiches, seize)[0]["guid"])      # trop tard : on n'insiste pas

    def test_la_pepite_de_midi_prend_la_nouvelle_de_17_h_30(self):
        liste = [self.entree("reseaux-a", self.MATIN), {**self.entree("reseaux-p", self.MATIN), "titre": "La taxe lapin annulée"}]
        fiches = {"a": {"rang": 0, "rang_une": 1}, "p": {"id": "pepite-x", "creneau": "midi"}}
        choix = lambda h: [e["guid"] for e in b.vitrine({}, liste, fiches, self.MATIN.replace(hour=h))]
        self.assertEqual(choix(8), ["reseaux-a#2026-12-24-11h15"])                   # jamais le matin
        self.assertEqual(choix(14), ["reseaux-p#2026-12-24-17h30"])
        fiches["p"]["creneau"] = "soir"
        self.assertNotIn("reseaux-p#2026-12-24-17h30", choix(14))                    # celle du soir reste sur Threads

    def test_une_nouvelle_sur_deux_parle_de_la_france(self):
        """1er janvier 2027 : en cinq jours, quatre nouvelles françaises sur dix-sept ; la grève du Samu et l'alerte au cadastre n'étaient allées que sur Threads."""
        titres = {"a": "Trump menace l'Iran de nouvelles frappes", "b": "Séisme majeur au Chili", "c": "Les urgentistes du Samu en grève le 4 janvier"}
        liste = [{**self.entree(f"reseaux-{k}", self.MATIN), "titre": x} for k, x in titres.items()]
        fiches = {k: {"rang": n, "france": k == "c", "rang_une": n + 1} for n, k in enumerate(titres)}
        choix = lambda envois, h: [e["guid"] for e in b.vitrine(envois, liste, fiches, self.MATIN.replace(hour=h))]
        self.assertEqual(choix({}, 8), ["reseaux-a#2026-12-24-11h15"])
        deja = {"reseaux-a#2026-12-24-11h15": {"quand": "2026-12-24T10:15:00Z", "reseaux": {"instagram": "1", "facebook": "2"}}}
        self.assertEqual(choix(deja, 14)[-1], "reseaux-c#2026-12-24-17h30")          # la première était étrangère
        fiches["a"]["france"] = True
        self.assertEqual(choix(deja, 14)[-1], "reseaux-b#2026-12-24-17h30")          # la première était française : la plus importante

    def test_les_stories_montrent_ce_que_la_page_n_a_pas_eu(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        titres = {"reseaux-s": "L'armée tchadienne contiendra-t-elle les attaques", "reseaux-a": "Le Bangladesh achète des chasseurs chinois",
                  "reseaux-b": "Ebola tue sept mille personnes au Congo", "reseaux-c": "Teddy Riner lance sa campagne en Guadeloupe"}
        liste = [{**self.entree(g, self.MATIN), "titre": t} for g, t in titres.items()]
        liste[0]["categorie"] = b.EDITION
        fiches = {g[8:]: {"rang": n, "rang_une": n + 1} for n, g in enumerate(titres) if n}
        b.envoyer(etat, liste, faux, self.MATIN, fiches)
        story = lambda: {g.split("#")[0]: (f["quand"][11:16], list(f["reseaux"])) for g, f in etat["envois"].items() if "#story-" in g}
        self.assertEqual(story(), {"reseaux-s": ("09:10", ["facebook", "instagram"])})                    # 10 h 10 : le scénario
        b.envoyer(etat, liste, faux, self.MATIN.replace(hour=12), fiches)
        self.assertEqual(story()["reseaux-c"], ("13:10", ["facebook", "instagram"]))                      # « a » est sur la page à 11 h 15, « b » est gardée pour 17 h 30
        b.envoyer(etat, liste, faux, self.MATIN.replace(hour=14), fiches)
        self.assertIn("reseaux-b#2026-12-24-17h30", etat["envois"])
        self.assertNotIn("reseaux-c#2026-12-24-17h30", etat["envois"])                       # montrée en story : pas reprise sur la page
        self.assertEqual(sum(g.startswith("reseaux-a#") for g in etat["envois"]), 1)
        self.assertEqual(len(story()), 2)                                                    # plus rien d'inédit à 16 h 40
        cle = next(g for g in etat["envois"] if g.startswith("reseaux-c#story-"))
        etat["envois"][cle]["reseaux"] = {}                                                  # retirée pour être remplacée (27 décembre 2026 : elle ne revenait pas)
        b.envoyer(etat, liste, faux, self.MATIN.replace(hour=12, minute=0), fiches)
        self.assertEqual(story()["reseaux-c"], ("13:10", ["facebook", "instagram"]))                      # même nouvelle, même heure
        etat["envois"][cle]["reseaux"].pop("instagram")
        n = len(faux.partis)
        b.envoyer(etat, liste, faux, self.MATIN.replace(hour=13, minute=20), fiches)
        self.assertEqual(len(faux.partis), n)                                                # son heure est passée : jamais une story en retard
        n = len(faux.partis)
        b.envoyer(etat, liste, faux, self.MATIN.replace(hour=14, minute=9), fiches)
        self.assertEqual(len(faux.partis), n)

    def test_image_de_story_en_plein_ecran(self):
        from PIL import Image
        source = next(Path(b.ROOT, "assets", "social", "meteo").glob("*.jpg"))
        with Image.open(b.image_story(source)) as im:
            self.assertEqual(im.size, (1080, 1920))

    def test_jamais_plus_de_dix_publications_en_attente(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        liste = [self.entree(f"reseaux-{n}", self.MATIN) for n in range(14)]
        fiches = {str(n): {"creneau": "matin", "rang": n} for n in range(14)}
        b.envoyer(etat, liste, faux, self.MATIN, fiches)
        self.assertEqual(max(sum(x == r for x, _ in faux.partis) for r in b.RESEAUX), 10)
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN, fiches), 0)
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN + dt.timedelta(hours=5), fiches), 3)         # trois actualités sur Threads (11 h est gardé pour le décryptage)

    def test_le_decryptage_va_la_ou_le_sujet_n_est_pas_passe(self):
        """26 décembre 2026 : un sujet passé sur Threads seul bloquait l'article sur Instagram et Facebook."""
        jour = dt.date(2026, 12, 24)
        self.assertEqual(b.reseaux_de({"creneau": "decryptage", "reseaux": ["instagram", "facebook"]}, jour), ("facebook", "instagram"))
        self.assertEqual(b.reseaux_de({"creneau": "decryptage"}, jour), b.RESEAUX)
        treize = dt.datetime(2026, 12, 24, 12, 5, tzinfo=dt.timezone.utc)
        envois = {"x": {"quand": "2026-12-24T13:00:00Z", "reseaux": {"instagram": "1"}}}
        self.assertEqual(b.heure_annonce(treize, envois), "2026-12-24T14:00:00Z")          # à une heure de 14 h et de 17 h 30
        self.assertEqual(b.heure_annonce(treize.replace(hour=16), envois), "2026-12-24T20:00:00Z")      # jamais collé au Reel du soir

    def test_le_decryptage_a_11_h_et_17_h_30_remplace_la_nouvelle(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        titres = {"a": "Séisme majeur au Chili", "b": "Trêve commerciale entre Pékin et Washington", "c": "Vol de fichiers de journalistes"}
        liste = [{**self.entree(f"reseaux-{k}", self.MATIN), "titre": t} for k, t in titres.items()]
        fiches = {k: {"creneau": "matin", "rang": n, "rang_une": n + 1} for n, k in enumerate(titres)}
        explique = lambda nom, titre, quand: {**self.entree(f"reseaux-{nom}", quand), "categorie": b.DECRYPTAGE, "titre": titre}
        fiches |= {n: {"creneau": "decryptage", "reseaux": list(b.RESEAUX)} for n in ("x", "y")}
        liste.append(explique("x", "Pourquoi le blé russe devient plus cher", self.MATIN))
        b.envoyer(etat, liste, faux, self.MATIN, fiches)
        page = lambda: {g.split("#")[0]: f["quand"][11:16] for g, f in etat["envois"].items() if "instagram" in f["reseaux"] and "#story" not in g}
        self.assertEqual(page(), {"reseaux-x": "10:00"})          # 11 h à Paris, et plus rien à 11 h 15
        self.assertEqual(set(etat["envois"]["reseaux-x"]["reseaux"]), set(b.RESEAUX))
        quinze = self.MATIN.replace(hour=14, minute=5)
        liste.append(explique("y", "Comment marche le nouveau vaccin", quinze))
        b.envoyer(etat, liste, faux, quinze, fiches)
        self.assertEqual(page(), {"reseaux-x": "10:00", "reseaux-y": "16:30"})
        self.assertNotIn("2026-12-24T10:00:00Z", [f["quand"] for g, f in etat["envois"].items() if g != "reseaux-x"])

    def test_threads_garde_tout(self):
        jeudi, vendredi = dt.date(2026, 12, 24), dt.date(2026, 12, 25)
        for fiche in ({"creneau": "soir", "rang": 0}, {"creneau": "matin", "rang": 1}):
            self.assertEqual(b.reseaux_de(fiche, jeudi), ("threads",))
        for fiche in ({"creneau": "edition"}, {"creneau": "pub"}):
            self.assertEqual(b.reseaux_de(fiche, jeudi), b.RESEAUX)
        for jour in (jeudi, vendredi):          # Instagram et Facebook reçoivent le Reel, du lundi au samedi
            self.assertEqual(b.reseaux_de({"id": "meteo-x", "creneau": "soir"}, jour), ("threads",))

    def test_le_scenario_part_a_9_h_et_les_actualites_sur_threads(self):
        etat, faux = {"depuis": self.MATIN.isoformat()}, FauxBuffer()
        liste = [self.entree("reseaux-a", self.MATIN), {**self.entree("reseaux-b", self.MATIN), "categorie": b.EDITION}]
        fiches = {"a": {"creneau": "matin", "rang": 0}, "b": {"creneau": "edition"}}
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN, fiches), 6)          # dont la story du scénario, sur deux réseaux
        self.assertEqual(etat["envois"]["reseaux-b"]["quand"], "2026-12-24T08:00:00Z")          # 9 h à Paris
        self.assertEqual(etat["envois"]["reseaux-a"]["reseaux"], {"threads": "threads-1"})
        self.assertEqual(b.envoyer(etat, liste, faux, self.MATIN, fiches), 0)

    def test_sur_threads_le_texte_du_scenario_garde_sa_question(self):
        e = {"titre": "T", "lien": "https://lesscenarios.fr/archives/x.html", "categorie": b.EDITION, "texte": "Enjeu.\n\nTrois suites possibles :\n" + "x" * 480 + "\n\nLaquelle ?"}
        self.assertEqual(b.message(e, "threads"), "T\n\nEnjeu.\n\nLaquelle\u00a0?\n\nNos trois scénarios expliqués\u00a0: https://lesscenarios.fr/archives/x.html")          # le lien de la page, pas l'accueil
        self.assertIn("xxx", b.message(e, "facebook"))

    def test_le_reel_part_une_seule_fois_sur_deux_reseaux(self):
        import tempfile
        refus = []

        class Lent(FauxBuffer):
            def programmer(self, canal, reseau, texte, ids, quand, reel=False, story=False):
                if not refus:
                    refus.append(1)
                    raise RuntimeError("vidéo en préparation")
                return super().programmer(canal, reseau, texte, ids, quand, reel)
        soir = dt.datetime(2026, 12, 24, 17, 25, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "reel.mp4").write_bytes(b"x")
            (Path(d) / "reel.json").write_text(json.dumps({"jour": "2026-12-24", "texte": "Texte"}), encoding="utf-8")
            etat, faux = {}, Lent()
            self.assertEqual(b.envoyer_reel(etat, Path(d), "19:30", faux, soir, attente=0), 0)
            self.assertEqual(faux.partis, [("facebook", "2026-12-24T18:30:00Z"), ("instagram", "2026-12-24T18:30:00Z")])
            b.envoyer_reel(etat, Path(d), "19:30", faux, soir, attente=0)
            self.assertEqual(len(faux.partis), 2)
            with self.assertRaises(RuntimeError):
                b.envoyer_reel({}, Path(d), "19:30", faux, soir + dt.timedelta(days=1), attente=0)
            (Path(d) / "reel.json").write_text(json.dumps({"id": "fetes", "jour": "2026-12-24", "texte": "Texte"}), encoding="utf-8")
            b.envoyer_reel(etat, Path(d), "19:30", faux, soir, attente=0)          # une vidéo à part s'ajoute au Reel météo
            self.assertEqual((len(faux.partis), sorted(etat["envois"])), (4, ["reel-2026-12-24", "reel-fetes"]))
            etat["envois"]["reel-fetes"]["reseaux"] = dict.fromkeys(("facebook", "instagram"), "retirée")
            (Path(d) / "reel.json").write_text(json.dumps({"id": "fetes", "jour": "2026-12-24", "texte": "Texte", "reseaux": ["threads", "facebook", "instagram"]}), encoding="utf-8")
            b.envoyer_reel(etat, Path(d), "00:00", faux, soir, attente=0)          # heure passée : tout repart au plus tôt, Threads compris
            self.assertEqual([r for r, _ in faux.partis[4:]], ["threads", "facebook", "instagram"])
            self.assertEqual(etat["envois"]["reel-fetes"]["quand"], "2026-12-24T17:30:00Z")

    def test_le_film_se_confie_la_veille_une_seule_fois(self):
        samedi = b.dt.datetime(2027, 1, 2, 13, 0, tzinfo=b.PARIS)
        self.assertTrue(b.film_a_faire({}, samedi))
        self.assertFalse(b.film_a_faire({"envois": {"reel-film-2027-01-03": {}}}, samedi))
        self.assertFalse(b.film_a_faire({}, samedi.replace(hour=18)))
        self.assertFalse(b.film_a_faire({}, samedi + b.dt.timedelta(days=1)))

        class Faux:
            partis = []
            def canaux(self): return "o", {"threads": "t"}
            def envoyer_fichier(self, org, f): return "v"
            def programmer(self, canal, reseau, texte, ids, quand, reel=False): self.partis.append(quand); return "i"
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "reel.mp4").write_bytes(b"x")
            (Path(d) / "reel.json").write_text(json.dumps({"id": "film-2027-01-03", "jour": "2027-01-03", "texte": "T", "reseaux": ["threads"]}), encoding="utf-8")
            self.assertEqual(b.envoyer_reel({}, Path(d), "15:00", Faux(), samedi, attente=0), 0)
            self.assertEqual(Faux.partis, ["2027-01-03T14:00:00Z"])

    def test_suivi_des_publications(self):
        maintenant = b.dt.datetime(2026, 12, 24, 16, 0, tzinfo=b.dt.timezone.utc)
        post = lambda reseau, statut, heure, **k: dict({"channelService": reseau, "status": statut, "dueAt": f"2026-12-24T{heure}:00Z", "text": "Titre"}, **k)
        etat = {"erreurs": []}
        b.suivre(etat, [post("facebook", "sent", "14:00"), post("instagram", "error", "14:00", error={"message": "refusée"}),
                         post("instagram", "scheduled", "15:00"), post("instagram", "scheduled", "17:00")], maintenant)
        self.assertEqual(len(etat["suivi"]), 4)
        self.assertEqual([e.split(" (")[0] for e in etat["erreurs"]], ["instagram : refusée", "instagram : pas encore publiée"])

    def test_longueur_des_textes(self):
        e = self.entree("a", self.MATIN)
        for reseau, maxi in b.LIMITES.items():
            self.assertLessEqual(len(b.message(e, reseau)), maxi)
            avec = b.message(e, reseau, "Le Monde, " * 40)
            self.assertLessEqual(len(avec), maxi)
            self.assertIn("Photos\u00a0: Le Monde", avec.split("\n")[-1])        # le crédit ferme le texte


class QuestionAuxLecteurs(unittest.TestCase):
    def test_threads_demande_un_pronostic(self):
        """La phrase vient de reseaux.texte_edition : si elle y change, ce test le dit."""
        import reseaux
        contenu = {"question_text": "Oui ?", "reponse": {"mot": "non", "pct": 80, "raison": "Car."}}
        with mock.patch.object(reseaux, "contenu_edition", return_value=contenu):
            texte = reseaux.texte_edition({"jour": "2027-01-02", "question": "Q"})
        e = {"titre": "T", "lien": "https://lesscenarios.fr/archives/x.html", "categorie": b.EDITION, "texte": texte}
        self.assertIn("oui ou non\u00a0? Donnez votre pronostic", b.message(e, "threads"))
        self.assertIn("que répondez-vous", b.message(e, "facebook"))


if __name__ == "__main__":
    unittest.main()
