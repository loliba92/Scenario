import datetime as dt
import unittest

import update_audience as u


def releves(n):
    return [{"date": (dt.date(2026, 12, 1) + dt.timedelta(days=i)).isoformat(), "total_usage": float(i)} for i in range(n)]


class GraphiqueCoutsTest(unittest.TestCase):
    def test_la_journee_en_cours_est_exclue(self):
        self.assertEqual(len(u.couts_par_jour(releves(10), "2026-12-10")), 8)

    def test_moyenne_sur_sept_jours(self):
        svg = u.graphique_couts(releves(10), "2026-12-31")
        self.assertIn("Moyenne sur 7 jours : <strong>1,00 $</strong>", svg)
        self.assertIn("<polyline", svg)

    def test_rien_avant_sept_jours(self):
        self.assertEqual(u.graphique_couts(releves(5), "2026-12-31"), "")


if __name__ == "__main__":
    unittest.main()
