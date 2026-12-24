import json
import unittest

import veille_flux as vf


class DomainesTest(unittest.TestCase):
    """Le 24 décembre 2026, une expression nommée FRANCE a écrasé le domaine « france » : tous les passages plantaient."""

    def test_les_domaines_restent_du_texte(self):
        self.assertEqual(vf.FRANCE, "france")
        json.dumps([vf.DOMAINES, vf.LETTRES])


if __name__ == "__main__":
    unittest.main()
