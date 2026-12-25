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

    def test_une_page_par_zone_qui_a_ses_nouvelles(self):
        titres = [{"id": str(n), "sens": "off", "titre": f"Nouvelle {n}"} for n in range(3)]
        zone = {"g": 1, "i": "x", "t": "Tempête", "s": 10, "v": 1}
        c = {"jour": "jeudi 24 décembre", "score": 40, "raison": "Sur 9 nouvelles, 6 inquiètent et 2 rassurent.", "tuiles": [{"nom": "France", **zone, "titres": titres}, {"nom": "Monde", **zone, "titres": titres[:1]}]}
        pages = m.pages(c)
        self.assertEqual(len(pages), 3)      # Monde, une seule nouvelle sans photo : pas de page ; la légende vient en deuxième
        for nom in ("Alarmant", "Inquiétant", "Mitigé", "Rassurant", "Excellent", "6 et 7"):
            self.assertIn(nom, pages[1])
        self.assertIn("+1 depuis hier", pages[2])
        self.assertEqual(m.fiche(c, "2026-12-24", len(pages))["images"], 3)
        self.assertIn("France 1/10, Monde 1/10", m.fiche(c, "2026-12-24", 2)["texte"])
        self.assertIn(m.REGLE, m.fiche(c, "2026-12-24", 2)["texte"])          # la note est toujours expliquée

    def test_chaque_nouvelle_porte_son_icone_et_plus_de_triangle(self):
        off = {"climat": {"sens": "off", "force": 3}, "domaine": "france"}
        titres = [{"id": str(n), "sens": "off", "titre": f"Nouvelle {n}", "photo": "data:,", "fiche": off} for n in range(3)]
        zone = {"g": 5, "i": "x", "t": "Mitigé", "s": 50, "v": 0}
        c = {"jour": "jeudi 24 décembre", "score": 50, "raison": "R", "tuiles": [{"nom": "France", **zone, "titres": titres}, {"nom": "Monde", **zone, "titres": []}]}
        page = m.pages(c)[2]
        self.assertEqual(page.count("bottom:12px"), 3)
        self.assertNotRegex(page, "[▲▼]")

    def test_les_domaines_restants_tiennent_sur_une_page(self):
        zone = {"g": 1, "i": "x", "t": "Tempête", "s": 10, "v": 0, "titres": []}
        photo = "data:image/jpeg;base64,x"
        autres = [{"id": f"{d}{n}", "sens": None, "domaine": d, "titre": f"{d} {n}", "source": d, **({"photo": photo} if n else {})}
                  for d in ("Culture", "Tech", "Sport") for n in range(3)]
        c = {"jour": "jeudi 24 décembre", "score": 40, "raison": "Sur 9 nouvelles, 6 inquiètent et 2 rassurent.", "tuiles": [{"nom": "France", **zone}, {"nom": "Monde", **zone}], "autres": autres}
        self.assertEqual([t["titre"] for t in m.page_commune(c)], ["Culture 1", "Culture 2", "Tech 1", "Sport 1"])      # quatre, toutes illustrées
        pages = m.pages(c)
        self.assertEqual(len(pages), 3)
        self.assertIn("Culture · Tech · Sport", pages[2])
        self.assertEqual(m.credits(c), "Culture, Tech, Sport")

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
