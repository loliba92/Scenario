import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hebdo"))
import generate_weekly_recap as g


class NavHebdo(unittest.TestCase):
    def test_menu_remplace_par_celui_du_site(self):
        t = '<body><nav class="topnav">\n  <div class="wrap"><a href="../archives.html">Archives</a></div>\n</nav><p>x</p>'
        r = g.mettre_nav_a_jour(t)
        for page in ("actualite.html", "climat.html", "a-venir.html", "sources.html"):
            self.assertIn(f'href="../{page}"', r)
        self.assertIn(">Éditions<", r)
        self.assertNotIn(">Archives<", r)
        self.assertTrue(r.endswith("<p>x</p>"))


if __name__ == "__main__":
    unittest.main()
