"""Longueur selon l'édition et phrases sans source (28 décembre 2026)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import texte_narration as tn


class FaitsEtLongueur(unittest.TestCase):
    def test_longueur_suit_l_edition(self):
        court = {"titre": "T", "date": "2026-12-29", "faits": ["mot " * 700], "essentiel": [], "comprendre": "", "question": "Q ?", "scenarios": []}
        self.assertTrue(500 <= tn.cible_mots(court) <= 560)
        self.assertEqual(tn.cible_mots(dict(court, faits=["mot " * 3000])), tn.MOTS_CIBLE)
        self.assertIn(f"environ {tn.cible_mots(court)} mots", tn.construire_prompt(court))

    def test_phrase_sans_source(self):
        juge = lambda *a, **k: ({"phrases": [{"phrase": "Les habitants fuient la ville.", "raison": "absent"}, {"phrase": "Une phrase absente du texte.", "raison": "x"}]}, {})
        self.assertEqual(tn.phrases_sans_source("Il pleut. Les habitants fuient la ville.", "Il pleut.", "c", juge), [("Les habitants fuient la ville.", "absent")])

    def test_juge_en_panne_ne_bloque_pas(self):
        def panne(*a, **k):
            raise RuntimeError
        self.assertEqual(tn.phrases_sans_source("Il pleut.", "Il pleut.", "c", panne), [])


if __name__ == "__main__":
    unittest.main()
