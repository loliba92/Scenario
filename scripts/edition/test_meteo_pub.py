import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import generate_meteo_pub as m  # noqa: E402


class ContenuTest(unittest.TestCase):
    def test_rien_sans_matiere(self):
        self.assertIsNone(m.contenu({"genere_le": "2026-12-24", "jours": {}}, {"jours": {}}))

    def test_une_nouvelle_n_apparait_qu_une_fois(self):
        vus = []
        france = m._nouvelles({"off": [["a", "L'Élysée avance la présidentielle"], ["b", "Un bébé défenestré"]], "on": []}, {}, vus)
        politique = m._nouvelles({"off": [["a", "L'Élysée avance la présidentielle"], ["c", "La présidentielle avancée par l'Élysée"],
                                          ["d", "Grève des transports à Lyon"]], "on": []}, {}, vus)
        self.assertEqual([t["id"] for t in france + politique], ["a", "d"])

    def test_une_page_par_zone_qui_a_ses_nouvelles(self):
        titres = [{"id": str(n), "sens": "off", "titre": f"Nouvelle {n}"} for n in range(3)]
        zone = {"g": -2, "i": "x", "t": "Tempête", "s": 10, "v": 3}
        c = {"jour": "jeudi 24 décembre", "score": 40, "tuiles": [{"nom": "France", **zone, "titres": titres}, {"nom": "Monde", **zone, "titres": titres[:1]}]}
        pages = m.pages(c)
        self.assertEqual(len(pages), 3)
        self.assertIn("+3° depuis hier", pages[1])
        self.assertEqual(m.fiche(c, "2026-12-24", len(pages))["images"], 3)

    def test_les_domaines_restants_tiennent_sur_une_page(self):
        zone = {"g": -2, "i": "x", "t": "Tempête", "s": 10, "v": 3, "titres": []}
        autres = [{"id": n, "sens": None, "domaine": n, "titre": f"Nouvelle {n}"} for n in ("Culture", "Tech", "Sport")]
        c = {"jour": "jeudi 24 décembre", "score": 40, "tuiles": [{"nom": "France", **zone}, {"nom": "Monde", **zone}], "autres": autres}
        pages = m.pages(c)
        self.assertEqual(len(pages), 3)
        self.assertIn("Culture · Tech · Sport", pages[1])


if __name__ == "__main__":
    unittest.main()
