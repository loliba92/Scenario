"""Tests de la purge du plan Actualités (fenêtre de 2 jours, marge contre la dérive horaire)."""
import unittest
from datetime import datetime, timedelta, timezone

import generate_post_edition as g

NS = ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
      'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">')


def entree_fr(jour, publie):
    return (f"<url><loc>https://lesscenarios.fr/archives/{jour}.html</loc><news:news><news:publication>"
            f"<news:name>Scénario</news:name><news:language>fr</news:language></news:publication>"
            f"<news:publication_date>{publie.isoformat(timespec='seconds')}</news:publication_date>"
            f"<news:title>t</news:title></news:news></url>")


class TestPurgeFrancais(unittest.TestCase):
    def test_entree_de_47h59_est_purgee(self):
        maintenant = datetime.now(g.PARIS_TZ)
        vieille = maintenant - timedelta(hours=47, minutes=59)
        recente = maintenant - timedelta(hours=20)
        xml = f"{NS}{entree_fr('2026-10-09', vieille)}{entree_fr('2026-10-10', recente)}</urlset>"
        out = g.update_sitemap_news_xml(xml, "2026-10-11", "Titre")
        self.assertNotIn("2026-10-09", out)
        self.assertIn("2026-10-10", out)
        self.assertIn("2026-10-11", out)

    def test_fuseau_paris_reel(self):
        d = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc).astimezone(g.PARIS_TZ)
        self.assertEqual(d.utcoffset(), timedelta(hours=1))      # heure d'hiver
        d = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc).astimezone(g.PARIS_TZ)
        self.assertEqual(d.utcoffset(), timedelta(hours=2))      # heure d'été


if __name__ == "__main__":
    unittest.main()
