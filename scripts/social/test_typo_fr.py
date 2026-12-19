import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_fr import fr


class TestTypoFr(unittest.TestCase):
    def test_espace_insecable_avant_les_signes_doubles(self):
        self.assertEqual(fr("Budget 2027 : le spectacle ?"), "Budget 2027 : le spectacle ?")
        self.assertEqual(fr("Stop ! Oui ; non"), "Stop ! Oui ; non")

    def test_guillemets(self):
        self.assertEqual(fr("Il dit « oui » !"), "Il dit « oui » !")

    def test_milliers_insecables(self):
        self.assertEqual(fr("Israël valide 3 000 logements"), "Israël valide 3\u00a0000 logements")
        self.assertEqual(fr("10 000 000 de personnes, en 2026 12 jours"), "10\u00a0000\u00a0000 de personnes, en 2026 12 jours")

    def test_texte_sans_signe_et_vide(self):
        self.assertEqual(fr("Bonjour tout le monde"), "Bonjour tout le monde")
        self.assertEqual(fr(""), "")


if __name__ == "__main__":
    unittest.main()
