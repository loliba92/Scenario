import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import point_focal as pf  # noqa: E402


def png(w=64, h=48, carre=None):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (30, 30, 30))
    if carre:
        ImageDraw.Draw(im).rectangle(carre, fill=(240, 200, 160))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


class PointFocalTest(unittest.TestCase):
    def setUp(self):
        self.cache = pf.CACHE
        pf.CACHE = Path(__file__).resolve().parent / "_cache_test.json"
        pf.recharger()

    def tearDown(self):
        pf.CACHE.unlink(missing_ok=True)
        pf.CACHE = self.cache
        pf.recharger()

    def test_validation_des_reponses_du_modele(self):
        self.assertEqual(pf._valide(58, 34.4), (58, 34))
        for mauvais in ((None, 3), (120, 3), (-1, 3), ("a", 3)):
            self.assertIsNone(pf._valide(*mauvais))

    def test_modele_utilise_puis_resultat_garde_sans_nouvel_appel(self):
        appels = []
        demander = lambda im, cle: appels.append(1) or (70, 30)    # noqa: E731
        lire = lambda src: png()
        self.assertEqual(pf.completer(["https://x/a.jpg"], cle="k", lire=lire, demander=demander), 1)
        self.assertEqual(pf.point("https://x/a.jpg"), (70, 30))
        self.assertEqual(pf.completer(["https://x/a.jpg"], cle="k", lire=lire, demander=demander), 0)
        self.assertEqual(len(appels), 1)

    def test_repli_local_si_le_modele_echoue_puis_reprise_avec_le_modele(self):
        def panne(im, cle):
            raise OSError("hors ligne")
        lire = lambda src: png(carre=(40, 5, 60, 20))             # noqa: E731
        pf.completer(["https://x/b.jpg"], cle="k", lire=lire, demander=panne)
        x, y = pf.point("https://x/b.jpg")
        self.assertTrue(0 <= x <= 100 and 0 <= y <= 100)
        self.assertEqual(pf.charger()["https://x/b.jpg"][2], "auto")
        self.assertEqual(pf.completer(["https://x/b.jpg"], cle="k", lire=lire, demander=lambda im, c: (50, 40)), 1)
        self.assertEqual(pf.charger()["https://x/b.jpg"][2], "modele")

    def test_image_illisible_ne_leve_rien(self):
        def casse(src):
            raise OSError("404")
        self.assertEqual(pf.completer(["https://x/c.jpg"], cle="k", lire=casse), 0)
        self.assertIsNone(pf.point("https://x/c.jpg"))

    def test_le_repli_prefere_la_zone_detaillee(self):
        from PIL import Image
        im = Image.open(io.BytesIO(png(carre=(40, 4, 60, 18))))
        x, y = pf.point_auto(im)
        self.assertGreater(x, 50)
        self.assertLess(y, 50)


if __name__ == "__main__":
    unittest.main()
