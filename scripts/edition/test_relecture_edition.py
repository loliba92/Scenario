import datetime as dt
import unittest

import relecture_edition as re_


class TestRelecture(unittest.TestCase):
    def test_le_forfait_sert_d_abord_au_proprietaire(self):
        mardi = dt.datetime(2026, 12, 29, 13, 30, tzinfo=re_.PARIS)
        self.assertTrue(re_.peut_relire(12, 20, mardi)[0])
        self.assertFalse(re_.peut_relire(72, 20, mardi)[0])                       # 28 % restants, il en faut 30 : 5 pour chacun des six jours
        self.assertTrue(re_.peut_relire(72, 20, mardi + dt.timedelta(days=1))[0])   # mercredi : 25 suffisent
        self.assertTrue(re_.peut_relire(95, 20, mardi + dt.timedelta(days=5))[0])   # dimanche : 5
        self.assertFalse(re_.peut_relire(12, 50, mardi)[0])
        self.assertFalse(re_.peut_relire(None, None, mardi)[0])

    def test_lundi_avant_dix_heures_compte_comme_dimanche(self):
        self.assertTrue(re_.peut_relire(95, 0, dt.datetime(2027, 1, 4, 9, 0, tzinfo=re_.PARIS))[0])
        self.assertFalse(re_.peut_relire(66, 0, dt.datetime(2027, 1, 4, 10, 0, tzinfo=re_.PARIS))[0])

    def test_dossier_donne_l_adresse_de_chaque_phrase(self):
        t = re_.edition({"h1": "Titre", "dek": ["Un <strong>fait</strong>."], "meta": {"x": "caché"}})
        self.assertEqual(t, "h1 = Titre\ndek[0] = Un fait .")

    def test_nouvelle_qui_depasse_la_question(self):
        d = {"jours": {"2026-12-28": [{"titre_fr": "Les États-Unis frappent Cuba", "recent": "b"}, {"titre_fr": "Le prix du blé recule", "recent": "a"}]}}
        self.assertEqual(len(re_.proches("Cuba : une invasion ?", d)), 1)


if __name__ == "__main__":
    unittest.main()
