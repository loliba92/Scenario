import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_fr import fr, page


class TestTypoFr(unittest.TestCase):
    def test_espace_insecable_avant_les_signes_doubles(self):
        self.assertEqual(fr("Budget 2027 : le spectacle ?"), "Budget 2027 : le spectacle ?")
        self.assertEqual(fr("Stop ! Oui ; non"), "Stop ! Oui ; non")

    def test_guillemets(self):
        self.assertEqual(fr("Il dit « oui » !"), "Il dit « oui » !")

    def test_milliers_insecables(self):
        self.assertEqual(fr("Israël valide 3 000 logements"), "Israël valide 3\u00a0000 logements")
        self.assertEqual(fr("10 000 000 de personnes, en 2026 12 jours"), "10\u00a0000\u00a0000 de personnes, en 2026 12 jours")

    def test_espace_oubliee(self):
        self.assertEqual(fr("Tchad: 56 soldats tués, à 12:30"), "Tchad\u00a0: 56 soldats tués, à 12:30")

    def test_page_entiere_sans_toucher_au_code(self):
        self.assertEqual(page('<style>a : b</style><p title="x : y">R&amp;D &#x27;a&#x27; ; <b>Aussi</b> : oui ?</p><script>c ? d : e</script>'),
                         '<style>a : b</style><p title="x : y">R&amp;D &#x27;a&#x27;\u00a0; <b>Aussi</b>\u00a0: oui\u00a0?</p><script>c ? d : e</script>')

    def test_texte_sans_signe_et_vide(self):
        self.assertEqual(fr("Bonjour tout le monde"), "Bonjour tout le monde")
        self.assertEqual(fr(""), "")


if __name__ == "__main__":
    unittest.main()
