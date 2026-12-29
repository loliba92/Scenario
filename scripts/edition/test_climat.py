import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import climat as c  # noqa: E402


def fiche(i, medias=10, sens=None, **kw):
    it = {"id": f"f{i}", "titre": f"Sujet numéro {i}", "titre_fr": f"Sujet numéro {i}", "en_clair": "Un résumé.", "medias": ["m"] * medias, **kw}
    if sens is not None:
        it["climat"] = {"sens": sens, "facteur": "x"}
    return it


class ScoreTest(unittest.TestCase):
    def test_le_temps_est_l_image_de_la_note(self):
        for s in range(101):
            attendu = "⛈️" if c.note(s) < 3 else "🌧️" if c.note(s) < 5 else "⛅" if c.note(s) == 5 else "🌤️" if c.note(s) < 8 else "☀️"
            self.assertEqual(c.meteo(s)[0], attendu, s)
            self.assertEqual(c.etiquette(s), "Inquiétant" if c.note(s) < 5 else "Mitigé" if c.note(s) == 5 else "Rassurant", s)

    def test_la_note_d_une_nouvelle_suit_le_sens_et_la_force(self):
        avis = [(s, f) for s, f in (("off", 3), ("off", 2), ("off", None), ("off", 1), ("on", 1), ("on", 2), ("on", 3))]
        self.assertEqual([c.note_de({"climat": {"sens": s, "force": f}}) for s, f in avis], [1, 3, 3, 5, 5, 7, 9])
        self.assertIsNone(c.note_de({}))

    def test_dix_nouvelles_un_peu_inquietantes_ne_valent_pas_dix_catastrophes(self):
        # L'ancienne température donnait -10° dans les deux cas.
        def notes(force):
            fiches = [fiche(i, sens="off") for i in range(10)]
            for f in fiches:
                f["climat"]["force"] = force
            return c.calculer(fiches)["score"]
        self.assertEqual([notes(f) for f in (1, 2, 3)], [50, 30, 10])

    def test_un_petit_ecart_ne_donne_pas_de_fleche(self):
        self.assertEqual([c.ecart_net(36, a) for a in (None, 30, 46, 22)], [None, 0, -1, 2])

    def test_moyenne_ponderee_off_vaut_3_et_on_vaut_7(self):
        # 3 sujets à 7 et 2 sujets à 3, de même poids : 27 / 5 = 5,4
        fiches = [fiche(i, sens="on") for i in range(3)] + [fiche(i + 3, sens="off") for i in range(2)]
        self.assertEqual(c.calculer(fiches)["score"], 54)
        self.assertEqual(c.calculer(fiches + [fiche(10, sens="off")])["score"], 50)      # 3 on, 3 off de même poids

    def test_un_sujet_tres_repris_pese_plus(self):
        fiches = [fiche(i, sens="on", medias=1) for i in range(5)] + [fiche(9, sens="off", medias=25)]
        self.assertLess(c.calculer(fiches)["score"], 40)

    def test_le_poids_est_l_importance_de_0_a_100(self):
        self.assertEqual([c.importance(fiche(i, medias=m)) for i, m in enumerate((0, 1, 5, 25, 40))], [0, 4, 20, 100, 100])   # plafonné à 25 médias

    def test_le_poids_d_un_sujet_se_mesure_a_l_importance(self):
        fiches = [fiche(i, sens="on", medias=5) for i in range(5)] + [fiche(9, sens="off", medias=25)]
        self.assertEqual(c.calculer(fiches)["score"], 50)                 # 5 × 20 contre 100

    def test_tous_les_sujets_comptent_quelle_que_soit_la_rubrique(self):
        fiches = [fiche(i, sens="off") for i in range(5)] + [fiche(9, sens="on", medias=25, domaine="politique-institutions")]
        self.assertEqual(c.calculer(fiches)["score"], 43)                 # (5 × 40 × 3 + 100 × 7) / 300 : toutes les rubriques comptent pareil

    def test_culture_et_sport_hors_score(self):
        # 21 décembre 2026 : le décès d'un chanteur était cité parmi les moteurs du climat des marchés.
        fiches = [fiche(i, sens="off") for i in range(5)] + [fiche(9, sens="on", medias=25, domaine=d) for d in ("sport", "culture-divertissement")]
        r = c.calculer(fiches)
        self.assertEqual(r["score"], 30)
        self.assertFalse(any(f["id"] == "f9" for f in r["facteurs"]))

    def test_moteurs_les_plus_forts_d_abord(self):
        fiches = [fiche(i, sens="off", medias=30 - i) for i in range(5)]
        fiches[4]["climat"]["force"] = 3
        self.assertEqual(c.calculer(fiches)["facteurs"][0]["id"], "f4")

    def test_la_force_pese_dans_le_score(self):
        fiches = [fiche(i, sens="off") for i in range(5)]
        for f in fiches[:4]:
            f["climat"]["force"] = 1
        fiches[4]["climat"]["sens"] = "on"
        fiches[4]["climat"]["force"] = 3
        self.assertEqual(c.calculer(fiches)["score"], 58)                 # quatre à 5, une à 9

    def test_un_sujet_sans_media_ne_pese_rien(self):
        fiches = [fiche(i, sens="off") for i in range(5)] + [fiche(9, sens="on", medias=0)]
        self.assertEqual(c.calculer(fiches)["score"], 30)

    def test_trop_peu_de_sujets_pas_de_score(self):
        self.assertIsNone(c.calculer([fiche(i, sens="off") for i in range(c.MIN_FICHES - 1)]))

    def test_doublons_et_fiches_ecartees_ignores(self):
        fiches = [fiche(i, sens="off") for i in range(4)] + [fiche(8, sens="on", doublon_de="f0"), fiche(9, sens="on", incoherent="x")]
        self.assertIsNone(c.calculer(fiches))

    def test_l_histogramme_compte_chaque_nouvelle_une_fois(self):
        r = c.calculer([fiche(i, sens="off") for i in range(4)] + [fiche(i + 10, sens="on") for i in range(3)] + [fiche(20, sens="neutre")])
        self.assertEqual((sum(r["temps"]), sum(r["temps"][:2]), sum(r["temps"][3:])), (r["nb"], r["inquietent"], r["rassurent"]))

    def test_un_ancien_jugement_sans_sens_ne_compte_pas(self):
        ancien = fiche(1)
        ancien["climat"] = {"effet": -2}
        self.assertIsNone(c.calculer([ancien] + [fiche(i, sens="off") for i in range(2, 6)]))

    def test_un_fait_deja_paru_n_est_pas_une_nouvelle_du_jour(self):
        """29 décembre 2026 : le bilan d'Ebola du 26, repris le 28 par un autre média, était cité en premier le 29."""
        f = lambda i, t: {"id": i, "titre": t}
        ebola = f("a", "Le virus Ebola fait plus de 7 000 morts en République démocratique du Congo")
        self.assertTrue(c.deja_paru(ebola, f("b", "Ebola : plus de 7.000 morts en République démocratique du Congo, un bilan sans précédent")))
        self.assertFalse(c.deja_paru(f("d", "Le virus Ebola fait plus de 8 000 morts en République démocratique du Congo".replace("plus de", "désormais")),
                                     f("e", "Épidémie d'Ebola en RDC : plus de 7 000 morts")))
        self.assertFalse(c.deja_paru(f("g", "Une bousculade avant un concert fait au moins 21 morts au Cameroun"),
                                     f("h", "Naufrage de migrants à Lampedusa : le bilan monte à 21 morts")))
        self.assertEqual(c._chiffres("En 2027, 7\u202f000 morts et 14 cas"), {"7000", "14"})

    def test_les_moteurs_de_la_veille_laissent_leur_place(self):
        off = [dict(fiche(i, sens="off", medias=m), titre_fr=t) for i, (m, t) in enumerate((
            (25, "SpaceX bride Starlink"), (20, "Missile abattu Finlande"), (15, "Séisme meurtrier Pérou"), (12, "Grève ferroviaire Italie"), (10, "Inondations massives Kinshasa")))]
        seul, suite = c.calculer(off), c.calculer(off, une="f0", veille=[{"id": "z", "titre": "Starlink limité par SpaceX"}])
        self.assertEqual([f["id"] for f in seul["facteurs"]], ["f0", "f1", "f2"])
        self.assertEqual([f["id"] for f in suite["facteurs"]], ["f1", "f2", "f3"])
        self.assertEqual((suite["score"], suite["nb"]), (seul["score"], seul["nb"]))      # elle compte toujours dans la note

    def test_les_sujets_affiches_sont_ceux_qui_pesent_dans_le_sens_du_resultat(self):
        off = [fiche(i, sens="off", medias=m) for i, m in enumerate((25, 20, 15, 12, 10, 8))]
        on = [fiche(i + 20, sens="on", medias=4) for i in range(4)]
        r = c.calculer(off + on)
        self.assertEqual(r["cote"], "off")                                          # score bas : on montre les « off »
        self.assertEqual([f["id"] for f in r["facteurs"]], ["f0", "f1", "f20"])        # deux dans le sens du résultat, le plus lourd en face
        self.assertEqual([f["id"] for f in c.calculer(off)["facteurs"]], ["f0", "f1", "f2"])      # rien en face : trois
        self.assertIn("f23", [f["id"] for f in c.calculer(off + on, une="f23")["facteurs"]])      # la première de l'accueil est toujours citée

    def test_appetit_montre_les_on_les_plus_lourds(self):
        on = [fiche(i, sens="on", medias=m) for i, m in enumerate((25, 20, 15, 12))]
        r = c.calculer(on + [fiche(30, sens="off", medias=2)])
        self.assertEqual((r["cote"], [f["id"] for f in r["facteurs"]]), ("on", ["f0", "f1", "f30"]))

    def test_neutre_montre_les_plus_lourds_de_chaque_cote(self):
        fiches = [fiche(i, sens="off", medias=10) for i in range(3)] + [fiche(i + 10, sens="on", medias=10) for i in range(3)]
        r = c.calculer(fiches)
        self.assertEqual((r["score"], r["cote"]), (50, "les deux"))
        self.assertEqual(sorted(f["sens"] for f in r["facteurs"]), ["off", "off", "on", "on"])

    def test_facteurs_les_plus_lourds_d_abord_avec_leur_part(self):
        fiches = [fiche(i, sens="on", medias=2) for i in range(5)] + [fiche(9, sens="off", medias=25)]
        f = c.calculer(fiches)["facteurs"]
        self.assertEqual((f[0]["id"], f[0]["sens"], f[0]["part"]), ("f9", "off", 71))      # 50 sur 70


def sujet(i, sens, medias=10, **kw):
    """Sujet dont le texte porte le sens voulu : off = mots d'inquiétude, on = mots de détente."""
    titre = f"Guerre et sanctions : tension numéro {i}" if sens == "off" else f"Accord de paix signé, numéro {i}"
    return {"id": f"s{i}", "titre": titre, "titre_fr": titre, "en_clair": "Un résumé.", "medias": ["m"] * medias, **kw}


class AnglaisTest(unittest.TestCase):
    def test_baisse_de_taux_en_anglais_donne_on(self):
        self.assertEqual(c.sens_du_texte("Fed announces rate cut as inflation falls")["sens"], "on")

    def test_ton_pessimiste_d_une_banque_centrale_donne_off(self):
        r = c.sens_du_texte("RBA interest rates: governor says difficult year ahead")
        self.assertEqual((r["sens"], r["portee"]), ("off", 2))

    def test_mot_court_s_arrete_a_la_fin_du_mot(self):
        self.assertIsNone(c.sens_du_texte("Global warming and a surgeon in the economy"))

    def test_49_3_et_censure_donnent_off(self):
        self.assertEqual(c.sens_du_texte("Budget 2027 : Lecornu entame son marathon de 49.3, malgré la censure")["sens"], "off")

    def test_faille_zero_day_donne_off(self):
        self.assertEqual(c.sens_du_texte("Microsoft Exchange : une faille zero-day critique")["sens"], "off")


class AvisDuModeleTest(unittest.TestCase):
    def fiche(self, titre, resume="", dom="economie-entreprises", i="a"):
        return {"id": i, "titre": titre, "en_clair": resume, "domaine": dom, "medias": ["A", "B"]}

    def avis(self, f, sens):
        return {f["id"]: {"empreinte": c._empreinte(f), "sens": sens, "v": c.VERSION_AVIS}}

    def test_le_modele_juge_toutes_les_actualites_une_seule_fois(self):
        appels = []

        def appel(prompt):
            appels.append(prompt)
            return {"items": [{"id": "a", "sens": "off"}, {"id": "b", "sens": "on"}, {"id": "c", "sens": "on"}]}
        fiches = [self.fiche("RBA : la banque centrale maintient ses taux", i="a"),
                  self.fiche("Une attaque fait huit morts", i="b"),
                  self.fiche("Un télescope publie ses premières images", dom="sciences-environnement", i="c")]
        cache = {}
        self.assertEqual(c.trancher(fiches, cache, appel), 3)               # aucune rubrique n'est écartée
        self.assertEqual(c.trancher(fiches, cache, appel), 0)               # déjà tranchés : pas de second appel
        self.assertEqual(len(appels), 1)

    def test_le_modele_doit_trancher_on_ou_off(self):
        f = self.fiche("RBA : la banque centrale maintient ses taux", i="a")
        cache = {}
        c.trancher([f], cache, lambda p: {"items": [{"id": "a", "sens": "neutre"}]})
        self.assertEqual(cache, {})                                         # « neutre » n'existe plus : la réponse est ignorée

    def test_reponse_en_liste_simple_acceptee(self):
        f = self.fiche("RBA : la banque centrale maintient ses taux", i="a")
        cache = {}
        self.assertEqual(c.trancher([f], cache, lambda p: [{"id": "a", "sens": "off"}]), 1)
        self.assertEqual(cache["a"]["sens"], "off")

    def test_l_avis_du_modele_l_emporte_sur_les_mots_cles(self):
        f = self.fiche("Accord signé sous la menace de droits de douane", i="a")
        c.classer([f], self.avis(f, "on"))
        self.assertEqual((f["climat"]["sens"], f["climat"]["facteur"]), ("on", "avis du modèle"))
        self.assertEqual(f["climat"]["importance"], c.importance(f))
        self.assertTrue(f["climat_ia"])

    def test_un_ancien_avis_avec_neutre_est_refait(self):
        f = self.fiche("Une attaque fait huit morts", i="a")
        c.classer([f], {"a": {"empreinte": c._empreinte(f), "sens": "neutre"}})
        self.assertNotEqual(f["climat"]["facteur"], "avis du modèle")
        self.assertNotIn("climat_ia", f)                                    # retour aux mots-clés

    def test_la_correction_manuelle_l_emporte_sur_tout(self):
        f = self.fiche("Une attaque fait huit morts", i="a")
        c.classer([f], self.avis(f, "off"), {"a": "on"})
        self.assertEqual((f["climat"]["sens"], f["climat"]["facteur"]), ("on", "correction manuelle"))
        self.assertTrue(f["climat_manuel"])

    def test_une_correction_neutre_retire_le_sujet_du_calcul(self):
        f = self.fiche("Une attaque fait huit morts", i="a")
        c.classer([f], {}, {"a": "neutre"})
        self.assertNotIn("climat", f)

    def test_un_titre_modifie_annule_l_ancien_avis(self):
        f = self.fiche("Une attaque fait huit morts", i="a")
        cache = self.avis(f, "on")
        f["titre"] = "Une attaque fait douze morts"
        c.classer([f], cache)
        self.assertEqual(f["climat"]["sens"], "off")                        # retour aux mots-clés

    def test_sans_avis_les_mots_cles_decident_sans_condition_de_rubrique(self):
        f = self.fiche("Une attaque fait huit morts", dom="sport", i="a")
        c.classer([f], {})
        self.assertEqual(f["climat"]["sens"], "off")

    def test_ni_avis_ni_mot_cle_le_sujet_ne_compte_pas(self):
        f = self.fiche("Une exposition de peinture ouvre ses portes", i="a")
        c.classer([f], {})
        self.assertNotIn("climat", f)

    def test_un_echec_du_modele_laisse_les_mots_cles(self):
        def appel(prompt):
            raise RuntimeError("panne")
        f = self.fiche("Accord signé sous la menace de droits de douane", i="a")
        self.assertEqual(c.trancher([f], {}, appel, journal=lambda *_: None), 0)

    def test_garde_fou_de_cout(self):
        fiches = [self.fiche(f"RBA {i} : la banque centrale maintient ses taux", i=str(i)) for i in range(400)]
        lots = []
        c.trancher(fiches, {}, lambda p: lots.append(p) or {"items": []})
        self.assertLessEqual(sum(p.count("- id=") for p in lots), c.MAX_PAR_PASSAGE)


class CorrectionsTest(unittest.TestCase):
    def test_attaque_au_sens_figure_ne_compte_pas(self):
        self.assertIsNone(c.sens_du_texte("Annonces de l'Arcom : nous ne pouvons accepter cette attaque attentatoire à la liberté"))

    def test_attaque_avec_victimes_compte(self):
        self.assertEqual(c.sens_du_texte("Une attaque ukrainienne fait huit morts dans le sud de la Russie")["sens"], "off")

    def test_menace_seule_ne_compte_plus(self):
        self.assertIsNone(c.sens_du_texte("Chat Control : l'UE échoue à s'entendre, menace sur la vie privée"))

    def test_senat_qui_adopte_le_budget_ne_prend_pas_la_censure(self):
        self.assertIsNone(c.sens_du_texte("Budget 2027 : le Sénat adopte le projet de loi", "Le gouvernement redoute une motion de censure."))


class PerimetreTest(unittest.TestCase):
    def test_sport_avec_mot_de_guerre_ne_compte_pas(self):
        self.assertIsNone(c.sens_du_texte("Football : l'attaque du PSG en crise", "", "sport"))

    def test_science_sans_ancrage_marche_ne_compte_pas(self):
        self.assertIsNone(c.sens_du_texte("Un missile d'essai observé depuis l'espace", "", "sciences-environnement"))

    def test_entreprise_spatiale_qui_perd_un_contrat_compte(self):
        r = c.sens_du_texte("Une entreprise spatiale perd un contrat : l'action chute en bourse", "", "sciences-environnement")
        self.assertEqual((r["sens"], r["portee"]), ("off", 2))


class SensTest(unittest.TestCase):
    def test_mots_d_inquietude_donnent_off(self):
        r = c.sens_du_texte("Une attaque massive fait huit morts dans le sud de la Russie")
        self.assertEqual((r["sens"], r["portee"]), ("off", 1))

    def test_mots_de_detente_donnent_on(self):
        self.assertEqual(c.sens_du_texte("Accord de paix signé", "Un cessez-le-feu entre en vigueur")["sens"], "on")

    def test_egalite_off_par_prudence(self):
        self.assertEqual(c.sens_du_texte("Un accord est signé malgré la menace de sanctions")["sens"], "off")

    def test_expressions_inversent_les_mots_qu_elles_contiennent(self):
        self.assertEqual(c.sens_du_texte("La fin de la guerre est annoncée")["sens"], "on")
        self.assertEqual(c.sens_du_texte("La Fed baisse ses taux", "avec une inflation en recul")["sens"], "on")
        self.assertEqual(c.sens_du_texte("La Fed relève ses taux")["sens"], "off")
        self.assertEqual(c.sens_du_texte("Tesla et SpaceX abandonnent leur fusion faute d'accord financier")["sens"], "off")

    def test_sans_mot_cle_ou_sans_lien_avec_les_marches_le_sujet_ne_compte_pas(self):
        self.assertIsNone(c.sens_du_texte("Ginette Kolinka, survivante d'Auschwitz, est morte"))
        self.assertIsNone(c.sens_du_texte("Le dernier album d'un chanteur sort vendredi"))
        self.assertIsNone(c.sens_du_texte("Un fait divers sans portée"))

    def test_les_marches_pesent_double(self):
        self.assertEqual(c.sens_du_texte("Le pétrole chute après un accord")["portee"], 2)
        self.assertEqual(c.sens_du_texte("Un attentat fait des victimes")["portee"], 1)

    def test_accents_et_apostrophes_typographiques(self):
        self.assertEqual(c.sens_du_texte("Faute d’accord, la trêve est rompue")["sens"], "off")

    def test_classer_pose_et_retire_le_jugement(self):
        fiches = [sujet(1, "off"), {"id": "x", "titre": "Un fait divers", "medias": []}]
        fiches[1]["climat"] = {"sens": "on", "portee": 2, "facteur": "ancien"}
        self.assertEqual(c.classer(fiches), 1)
        self.assertEqual(fiches[0]["climat"]["sens"], "off")
        self.assertNotIn("climat", fiches[1])


class HistoriqueTest(unittest.TestCase):
    def test_enregistre_le_score_et_la_variation(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            for jour, sens in (("2026-12-09", "on"), ("2026-12-10", "off")):
                don = {"genere_le": jour, "jours": {jour: [sujet(i, sens) for i in range(6)]}}
                res = c.mettre_a_jour(don, journal=lambda *_: None, chemin=chemin)
            self.assertEqual(res["score"], 30)
            self.assertEqual(res["variation"], -40)
            self.assertEqual(sorted(c.charger(chemin)["jours"]), ["2026-12-09", "2026-12-10"])

    def test_le_climat_du_jour_ne_compte_que_les_actualites_du_jour(self):
        don = {"genere_le": "2026-12-10", "jours": {"2026-12-08": [sujet(i, "on") for i in range(6)], "2026-12-09": [sujet(i + 10, "off") for i in range(6)],
                                                      "2026-12-10": [sujet(i + 20, "off") for i in range(6)]}}
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            res = c.mettre_a_jour(don, journal=lambda *_: None, chemin=chemin)
            self.assertEqual(res["score"], 30)                                   # la veille « on » ne compte pas
            self.assertEqual(res["nb"], 6)

    def test_les_deux_cotes_sont_gardes_pour_l_ordinateur(self):
        don = {"genere_le": "2026-12-10", "jours": {"2026-12-10": [sujet(i, "off") for i in range(6)] + [sujet(i + 10, "on") for i in range(2)]}}
        with tempfile.TemporaryDirectory() as d:
            res = c.mettre_a_jour(don, journal=lambda *_: None, chemin=Path(d) / "c.json")
        self.assertEqual((len(res["cotes"]["off"]), len(res["cotes"]["on"])), (3, 2))

    def test_un_jour_trop_ancien_sort_de_la_fenetre(self):
        don = {"genere_le": "2026-12-10", "jours": {"2026-12-07": [sujet(i, "on") for i in range(6)], "2026-12-10": [sujet(i + 20, "off") for i in range(6)]}}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(c.mettre_a_jour(don, journal=lambda *_: None, chemin=Path(d) / "c.json")["score"], 30)

    def test_sans_assez_de_sujets_rien_n_est_ecrit(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            don = {"genere_le": "2026-12-10", "jours": {"2026-12-10": [sujet(1, "off")]}}
            self.assertIsNone(c.mettre_a_jour(don, journal=lambda *_: None, chemin=chemin))
            self.assertFalse(chemin.exists())


class CourbeTest(unittest.TestCase):
    def histo(self, scores):
        return {"version": 1, "jours": {f"2026-12-{6 + i:02d}": {"score": v, "etiquette": c.etiquette(v), "nb": 9, "facteurs": [], "variation": None}
                                        for i, v in enumerate(scores)}}

    def test_les_jours_deja_en_memoire_sont_reconstitues(self):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / "climat.json"
            don = {"genere_le": "2026-12-08", "jours": {j: [sujet(i + n * 10, e) for i in range(6)] for n, (j, e) in enumerate((("2026-12-06", "on"), ("2026-12-07", "on"), ("2026-12-08", "off")))}}
            c.mettre_a_jour(don, journal=lambda *_: None, chemin=chemin)
            histo = c.charger(chemin)
            self.assertEqual({j: v["score"] for j, v in histo["jours"].items()}, {"2026-12-06": 70, "2026-12-07": 70, "2026-12-08": 30})    # chaque jour pour lui-même
            self.assertEqual([v["variation"] for v in histo["jours"].values()], [None, 0, -40])

    def test_le_bloc_contient_le_graphique_des_sept_jours(self):
        self.assertIn("<svg>7 jours</svg>", c.bloc_html(self.histo([30, 55, 70]), semaine="<svg>7 jours</svg>"))


class AffichageTest(unittest.TestCase):
    HISTO = {"version": 1, "jours": {"2026-12-10": {"score": 34, "etiquette": "Prudence", "nb": 12, "variation": -6,
                                                   "facteurs": [{"id": "a", "titre": "Conflit & sanctions", "sens": "off", "part": 41, "facteur": "x"}]}}}

    def test_bloc_page(self):
        h = c.bloc_html(self.HISTO)
        self.assertIn('id="climat"', h)
        self.assertNotIn("isk o", h)                            # « risk on / off » n'est plus écrit nulle part
        self.assertNotIn("/10", h)                              # la note du jour ouvre la page : elle n'est pas répétée ici

    def test_la_raison_de_la_note_ne_la_contredit_jamais(self):
        self.assertEqual(c.raison({"score": 37, "nb": 95, "inquietent": 52, "rassurent": 21}), "95 nouvelles")
        self.assertEqual(c.raison({"score": 37}), c.meteo(37)[2])

    def test_une_frappe_ne_rassure_jamais(self):
        def cote(titre):
            it = {"id": "x", "titre_fr": titre, "medias": ["a"], "domaine": "international"}
            c.classer([it], {"x": {"empreinte": c._empreinte(it), "v": c.VERSION_AVIS, "sens": "on", "force": 2}})
            return c.cote_de(it)
        self.assertEqual(cote("L'armée américaine frappe un bateau de drogue dans le Pacifique, trois survivants"), "off")
        self.assertEqual(cote("Trump écarte un plan d'attaque immédiat contre l'Iran"), "on")
        self.assertEqual(cote("Fin des frappes sur Kiev"), "on")

    def test_mitige_et_rassurant_ne_se_confondent_pas(self):
        self.assertIn('class="brume"', c.icone(c.meteo(60)[0]))
        self.assertEqual([c.icone(m[1]) for m in c.METEO if m[1] != "🌤️"], ["⛈️", "🌧️", "⛅", "☀️"])

    def test_titre_entier_s_il_tient(self):
        self.assertEqual(c.titre_lisible({"titre": "x", "titre_fr": "Le pape prie pour la paix", "titre_court": "Pape prie pour paix"}), "Le pape prie pour la paix")
        self.assertEqual(c.titre_lisible({"titre": "x", "titre_fr": "Mot " * 30, "titre_court": "Court"}), "Court")

    def test_sans_score_rien_n_est_affiche(self):
        self.assertEqual(c.bloc_html({"version": 1, "jours": {}}), "")


class Glissant24hTest(unittest.TestCase):
    def test_le_jour_en_cours_prend_les_24_dernieres_heures(self):
        def f(i, quand):
            return {"id": i, "recent": quand}
        donnees = {"genere_le": "2026-12-24", "jours": {
            "2026-12-23": [f("vieille", "2026-12-23T06:00:00+01:00"), f("soir", "2026-12-23T20:00:00+01:00")],
            "2026-12-24": [f("matin", "2026-12-24T07:00:00+01:00")]}}
        self.assertEqual({it["id"] for it in c._fenetre(donnees, "2026-12-24")}, {"soir", "matin"})
        self.assertEqual({it["id"] for it in c._fenetre(donnees, "2026-12-23")}, {"vieille", "soir"})


class ParNiveauTest(unittest.TestCase):
    def test_chaque_colonne_ouvre_exactement_ses_nouvelles(self):
        import json
        import climat as c
        donnees = json.loads((c.ROOT / "data" / "actualite.json").read_text(encoding="utf-8"))
        jour = donnees["genere_le"]
        niveaux = c.par_niveau(donnees, jour)
        self.assertEqual([len(n) for n in niveaux], c.repartition(c.pesees_de(c._fenetre(donnees, jour))))
        ids = [i for n in niveaux for i, _ in n]
        self.assertEqual(len(ids), len(set(ids)))


class BilanHumainTest(unittest.TestCase):
    """Cinq morts ou plus : toujours alarmant ; d'un à quatre : inquiétant, sauf guerre ou attentat (propriétaire, 26 décembre 2026)."""

    def test_le_nombre_de_morts_lu_dans_le_titre(self):
        for titre, n in (("Au moins 115 morts à Kinshasa", 115), ("Une frappe de drone en Irak tue au moins quatre personnes", 4), ("Des dizaines de morts au Soudan", 20),
                         ("Une fusillade fait un mort et un blessé", 1), ("Morbihan : deux personnes meurent noyées", 2), ("Vingt-sept morts dans un attentat", 27),
                         ("Des séismes ont pu tuer près de 35\u00a0000 personnes", 35000), ("Quatre Casques bleus tués dans le Golan", 4),
                         ("Clint Eastwood est mort à 96 ans", 0), ("L'ex-ministre, condamnée à mort, revient", 0), ("Un enfant de 3 mois hospitalisé", 0), ("12 blessés à Lyon", 0)):
            self.assertEqual(c.bilan_morts(titre), n, titre)

    def test_la_note_suit_le_bilan(self):
        def note(titre, force, sens="off", en_clair=""):
            it = {"id": "x", "titre_fr": titre, "titre": titre, "en_clair": en_clair, "medias": ["a"], "domaine": "societe"}
            c.classer([it], {"x": {"empreinte": c._empreinte(it), "sens": sens, "force": force, "v": c.VERSION_AVIS}})
            return c.note_montree(it)
        self.assertEqual(note("Un accident de car fait cinq morts", 2), 1)
        self.assertEqual(note("Une fusillade à Villejuif fait un mort", 3), 3)
        self.assertEqual(note("Quatre soldats tués à la frontière", 3), 1)                 # guerre : l'avis du modèle reste
        self.assertEqual(note("Une explosion fait deux morts", 3, en_clair="La police parle d'un attentat."), 1)
        self.assertEqual(note("Procès de l'incendie qui a fait 13 morts", 2), 3)           # un rappel n'est pas un bilan
        self.assertEqual(note("Un accord après le séisme aux 300 morts", 2, "on"), 7)      # une bonne nouvelle le reste

if __name__ == "__main__":
    unittest.main()


class SansBandeTest(unittest.TestCase):
    def test_culture_et_sport_sans_bande(self):
        import climat as c
        avis = {"sens": "off", "force": 2}
        self.assertIsNone(c.position_risque({"domaine": "culture-divertissement", "climat": avis}))
        self.assertIsNone(c.position_risque({"domaine": "sport", "climat": avis}))
        self.assertIsNotNone(c.position_risque({"domaine": "international", "climat": avis}))


class PhotoMeteoPageTest(unittest.TestCase):
    def test_photo_du_temps_et_credit(self):
        import climat as c
        self.assertEqual(c.photo_meteo(14), ("assets/meteo/tempete.jpg", "Salem Raju"))
        self.assertEqual(c.photo_meteo(90)[0], "assets/meteo/soleil.jpg")
        for i in range(5):
            self.assertTrue((Path(__file__).resolve().parents[2] / f"assets/meteo/{c.PHOTOS_METEO[i][0]}.jpg").exists())
