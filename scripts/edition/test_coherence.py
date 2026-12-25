import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coherence as c

BRIEF = {"date": "2026-12-26", "faits_verifies": ["Aucune usine ne produira avant 2028."]}
TEXTE = {"h1": "x", "essentiel_box": ["Les réserves seraient vides avant 2027."], "cards": {"stable": {"why": ["Tout va bien ici."]}}}


def rep(passage, correction):
    return lambda *a, **k: ({"problemes": [{"passage": passage, "correction": correction, "raison": "date"}]}, {"cost": 0.01})


class Coherence(unittest.TestCase):
    def test_date_corrigee(self):
        n, j, cout = c.relire(TEXTE, BRIEF, "", appel=rep("Les réserves seraient vides avant 2027.", "Les réserves seraient vides avant 2028."))
        self.assertEqual((n["essentiel_box"], cout), (["Les réserves seraient vides avant 2028."], 0.01))
        self.assertTrue(j[0].startswith("corrigé"))

    def test_rien_d_invente(self):
        for a, b in (("Les réserves seraient vides avant 2027.", "Les réserves seraient vides en 2031."), ("Une phrase absente du texte.", "Autre chose."),
                     ("Tout va bien ici.", "Tout va bien ici, " + "et encore " * 20)):
            self.assertEqual(c.relire(TEXTE, BRIEF, "", appel=rep(a, b))[0], TEXTE)

    def test_panne_sans_effet(self):
        def panne(*a, **k):
            raise OSError
        self.assertEqual(c.relire(TEXTE, BRIEF, "", appel=panne), (TEXTE, [], 0.0))


if __name__ == "__main__":
    unittest.main()
