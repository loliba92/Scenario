import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_pub as m  # noqa: E402
import ondes  # noqa: E402


class ContenuTest(unittest.TestCase):
    def test_rien_sans_matiere(self):
        self.assertIsNone(m.contenu({"genere_le": "2026-12-24", "jours": {}}, {"jours": {}}))

    def test_une_nouvelle_n_apparait_qu_une_fois(self):
        vus = []
        france = m._nouvelles({"off": [["a", "L'Élysée avance la présidentielle"], ["b", "Un bébé défenestré"]], "on": []}, {}, vus)
        politique = m._nouvelles({"off": [["a", "L'Élysée avance la présidentielle"], ["c", "La présidentielle avancée par l'Élysée"],
                                          ["d", "Grève des transports à Lyon"]], "on": []}, {}, vus)
        self.assertEqual([t["id"] for t in france + politique], ["a", "d"])

    def test_rien_de_ce_que_les_reseaux_ont_deja_montre(self):
        import json, tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "meteo.json"
            f.write_text(json.dumps({"date": "2026-12-24", "titres": ["Emprunt record de 340 milliards en 2027"],
                                     "precedentes": [{"id": "", "titre": "Ancienne nouvelle", "jour": "2026-12-20"}]}), encoding="utf-8")
            etat = {"p": {"id": "p", "titre": "Le BHV ferme ses portes", "jour": "2026-12-25"}, "v": {"id": "v", "titre": "Vieux sujet", "jour": "2026-12-20"}}
            with mock.patch.object(m.reseaux, "METEO_JSON", f), mock.patch.object(m.reseaux, "charger_etat", lambda: etat), \
                    mock.patch.object(m.reseaux, "retenues", lambda *a: []):
                vus = m.deja_publiees({"genere_le": "2026-12-25", "jours": {}})
                self.assertEqual(m.reseaux.nouvelles_meteo("2026-12-23", sauf="2026-12-24"), [])     # refaire le soir même ne s'exclut pas
        self.assertEqual([v["titre"] for v in vus], ["Emprunt record de 340 milliards en 2027", "Le BHV ferme ses portes"])
        zone = {"off": [["a", "La France va emprunter un montant record de 340 milliards d'euros"], ["p", "Autre titre du BHV"], ["n", "Grève des transports à Lyon"]], "on": []}
        self.assertEqual([t["id"] for t in m._nouvelles(zone, {}, vus)], ["n"])

    def test_la_couverture_porte_les_notes_et_la_legende(self):
        titres = [{"id": str(n), "sens": "off", "titre": f"Nouvelle {n}", **({"photo": "data:,"} if n == 0 else {})} for n in range(3)]
        zone = {"g": 1, "i": "x", "t": "Tempête", "s": 10, "v": 1}
        c = {"jour": "jeudi 24 décembre", "score": 40, "raison": "9 nouvelles", "tuiles": [{"nom": "France", **zone, "titres": titres}, {"nom": "Monde", **zone, "titres": titres[1:]}]}
        pages = m.pages(c)
        self.assertEqual(len(pages), 2)      # la couverture et la seule nouvelle qui a sa photo
        for nom in ("Alarmant", "Inquiétant", "Mitigé", "Rassurant", "Excellent", "6 et 7"):
            self.assertIn(nom, pages[0])
        self.assertEqual(m.fiche(c, "2026-12-24", len(pages))["images"], 2)
        self.assertIn("France 1/10, Monde 1/10", m.fiche(c, "2026-12-24", 2)["texte"])
        self.assertIn(m.REGLE, m.fiche(c, "2026-12-24", 2)["texte"])          # la note est toujours expliquée

    def test_chaque_nouvelle_porte_son_icone_et_plus_de_triangle(self):
        off = {"climat": {"sens": "off", "force": 3}, "domaine": "france"}
        titres = [{"id": str(n), "sens": "off", "titre": f"Nouvelle {n}", "photo": "data:,", "fiche": off} for n in range(3)]
        zone = {"g": 5, "i": "x", "t": "Mitigé", "s": 50, "v": 0}
        c = {"jour": "jeudi 24 décembre", "score": 50, "raison": "R", "tuiles": [{"nom": "France", **zone, "titres": titres}, {"nom": "Monde", **zone, "titres": []}]}
        pages = m.pages(c)[1:]
        self.assertEqual([p.count('class="tps"') for p in pages], [1, 1, 1])
        self.assertNotRegex("".join(pages), "[▲▼]")

    def test_la_france_a_toujours_quatre_nouvelles(self):
        from unittest import mock
        noms = ("Grève Marseille", "Séisme Strasbourg", "Tunnel Fréjus", "Incendie Corse", "Vendanges Champagne", "Musée Bordeaux")
        par_id = {str(n): {"id": str(n), "titre": t, "note": 2 if n else 4, "medias": ["x"] * n, "resume": "r"} for n, t in enumerate(noms)}
        zone, vus = {"off": [[str(n), t] for n, t in enumerate(noms)], "on": []}, [{"id": "5", "titre": noms[5]}]
        x = {"nom": "France", "titres": m._nouvelles(zone, par_id, vus)}
        self.assertEqual([t["id"] for t in x["titres"]], ["0"])                       # une seule grande nouvelle encore jamais montrée
        x["reserve"] = m.reserve(zone, par_id, vus)
        self.assertEqual([t["id"] for t in x["reserve"]], ["4", "3", "2", "1"])       # la 5 est déjà parue : elle ne revient pas
        for t in x["reserve"][1:] + x["titres"]:
            t["photo"] = "data:,"
        with mock.patch.object(m.banque_photos, "choisir", lambda *a, **k: None), mock.patch.object(m.reseaux, "meilleure_photo", lambda *a, **k: None):
            m.telecharger({"tuiles": [x]}, Path("."))
        self.assertEqual({t["id"] for t in x["titres"]}, {"0", "1", "2", "3"})        # quatre, toutes avec leur photo

    def test_jamais_de_carte_sans_photo(self):
        """26 décembre 2026 : la frappe au Yémen est partie sans image dans la page Monde."""
        from unittest import mock
        par_id = {str(n): {"id": str(n), "titre": t, "note": 2, "medias": ["x"] * n} for n, t in enumerate(("Séisme Chili", "Vote Kenya", "Grève Corée", "Incendie Brésil", "Mine Inde"))}
        zone = {"off": [[k, x["titre"]] for k, x in par_id.items()], "on": []}
        reserve = m.reserve(zone, par_id, [], medias_min=m.MEDIAS_RESERVE)
        self.assertEqual([t["id"] for t in reserve], ["4", "3"])
        for t in reserve:
            t["photo"] = "data:,"
        x = {"nom": "Monde", "titres": [{"id": "y", "sens": "off", "titre": "Yémen"}, {"id": "o", "sens": "on", "titre": "Onu", "photo": "data:,"}], "reserve": reserve}
        with mock.patch.object(m.banque_photos, "choisir", lambda *a, **k: None), mock.patch.object(m.reseaux, "meilleure_photo", lambda *a, **k: None):
            m.telecharger({"tuiles": [x]}, Path("."))
        self.assertEqual([t["id"] for t in x["titres"]], ["4", "3", "o"])

    def test_une_photo_en_grand_par_nouvelle(self):
        """Demande du propriétaire, 26 décembre 2026 : le style du Reel, une nouvelle par image ; dix images au plus."""
        zone = {"g": 1, "i": "x", "t": "Alarmant", "s": 10, "v": 0}
        neuf = lambda nom, n, **k: [{"id": f"{nom}{i}", "sens": "off", "titre": f"{nom} {i}", "source": nom, "photo": "data:image/jpeg;base64,x", **k} for i in range(n)]
        c = {"jour": "jeudi 24 décembre", "score": 40, "raison": "9 nouvelles", "tuiles": [{"nom": "France", **zone, "titres": neuf("France", 5)}, {"nom": "Monde", **zone, "titres": neuf("Monde", 2)}],
             "autres": neuf("Culture", 3, domaine="Culture") + [{"id": "s", "sens": None, "domaine": "Sport", "titre": "Sport sans photo"}]}
        self.assertEqual([n for n, _ in m.a_montrer(c)], ["France"] * 4 + ["Monde"] * 2 + ["Culture"] * 2)
        pages = m.pages(c)
        self.assertEqual(len(pages), 9)                      # la couverture et huit nouvelles
        self.assertTrue(all(p.count("<h3") == 1 for p in pages[1:]))
        self.assertNotIn("Sport", "".join(pages))
        self.assertEqual(m.credits(c), "France, Monde, Culture")

    def test_la_semaine_a_la_meme_echelle_pour_les_trois_zones(self):
        histo = {"jours": {f"2026-12-{n}": {"score": 40, "sur": 10} for n in range(18, 25)}}
        par_jour = {f"2026-12-{n}": {"france": {"s": n}, "international": {"s": 31}} for n in range(18, 25)}
        zones = ondes.zones("2026-12-24", histo, par_jour)
        self.assertEqual([z["nom"] for z in zones], ["Toute l'actualité", "France", "Monde"])
        self.assertEqual(zones[1]["points"][-1], ("jeudi", 24))
        self.assertTrue(ondes.complete(zones))
        self.assertIn(">3<span", m.semaine(zones))
        self.assertFalse(ondes.complete(ondes.zones("2026-12-24", {}, {})))

    def test_l_onde_passe_par_les_mesures_sans_rien_inventer(self):
        mesures = [13, -1, -6, -2, -6, 13, 4]
        onde = ondes.ondule(mesures)
        self.assertEqual([round(g, 6) for g in onde[::24]], mesures)
        self.assertGreaterEqual(min(onde), -6 - 1e-9)
        self.assertLessEqual(max(onde), 13 + 1e-9)
        self.assertEqual(ondes.sans_trou([("a", None), ("b", 3), ("c", None)]), [3, 3, 3])


if __name__ == "__main__":
    unittest.main()
