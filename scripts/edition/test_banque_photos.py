import json
import re
import tempfile
import unittest
from pathlib import Path

import banque_photos as b


class BanqueTest(unittest.TestCase):
    BANQUE = {"Donald Trump": {"type": "personne", "mots": ["Trump"], "sauf": "Trump Jr", "photos": [{"fichier": "t1.jpg", "credit": "A"}, {"fichier": "t2.jpg", "credit": "B"}]},
              "ONU": {"type": "lieu", "mots": ["ONU"], "photos": [{"fichier": "o1.jpg", "credit": "C"}]}}

    def test_la_personne_passe_avant_le_lieu_et_les_homonymes_sont_ecartes(self):
        self.assertEqual(b.sujet_de("L’ONU répond à Trump", self.BANQUE), "Donald Trump")
        self.assertEqual(b.sujet_de("Trump Jr devant l’ONU", self.BANQUE), "ONU")
        self.assertIsNone(b.sujet_de("Les trumpistes divisés", self.BANQUE))

    def test_chacune_son_tour_et_jamais_deux_fois_dans_un_meme_carrousel(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for n in ("t1.jpg", "t2.jpg"):
                (d / n).write_bytes(b"x")
            choisir = lambda **k: b.choisir("Trump parle", self.BANQUE, d / "u.json", d, **k)
            self.assertEqual([choisir()[1] for _ in range(3)], ["A", "B", "A"])
            self.assertIsNone(choisir(exclues={"t1.jpg", "t2.jpg"}))
            self.assertIsNone(b.choisir("L’ONU se réunit", self.BANQUE, d / "u.json", d))      # fichier absent : photo du média

    def test_un_theme_cite_en_fin_de_titre_n_est_que_le_decor(self):
        banque = {"Ukraine": {"type": "theme", "mots": ["Ukraine"], "photos": [{}, {}, {}]}}
        self.assertEqual(b.sujet_de("L’Ukraine et ses alliés demandent une trêve plus longue", banque), "Ukraine")
        self.assertIsNone(b.sujet_de("SpaceX reconnaît avoir limité Starlink en Ukraine", banque))

    def test_un_mot_commun_est_reconnu_en_tete_de_titre(self):
        banque = {"Hôpital": {"type": "theme", "mots": ["urgences"], "photos": [1, 2, 3]}, "Italie": {"type": "lieu", "mots": ["Rome"], "photos": [1]}}
        self.assertEqual(b.sujet_de("Urgences : le Samu appelle à une grève", banque), "Hôpital")
        self.assertIsNone(b.sujet_de("Le fleuve rome ses digues", banque))

    def test_la_banque_du_depot_est_complete(self):
        banque = json.loads(b.BANQUE.read_text(encoding="utf-8"))
        for nom, s in banque.items():
            self.assertTrue(s["mots"], nom)
            re.compile(s.get("sauf", ""))
            for p in s["photos"]:
                self.assertTrue((b.DOSSIER / p["fichier"]).is_file(), p["fichier"])
                self.assertTrue(p["credit"] and p["licence"] and p["origine"].startswith(("https://commons.wikimedia.org/", "https://www.pexels.com/")), nom)


if __name__ == "__main__":
    unittest.main()
