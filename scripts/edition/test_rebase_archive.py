import unittest
import generate_post_edition as g


class RebaseArchive(unittest.TestCase):
    def test_liens_racine_prefixes_mais_pas_les_absolus(self):
        h = g.rebase_links_for_archive_copy(
            '<a href="/">A</a><a href="climat.html">C</a><a href="//cdn.x/y.js">S</a><a href="#z">Z</a><img src="assets/a.jpg">')
        self.assertIn('href="/"', h)
        self.assertNotIn('..//', h)
        self.assertIn('href="../climat.html"', h)
        self.assertIn('href="//cdn.x/y.js"', h)
        self.assertIn('href="#z"', h)
        self.assertIn('src="../assets/a.jpg"', h)


if __name__ == "__main__":
    unittest.main()
