"""La présentation « journal » d'une édition garde le texte et les repères lus par les autres programmes."""
import sys
import unittest
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.path.insert(0, str(ICI.parent / "podcast"))
import edition_journal as ej
import generate_podcast as gp

ARCHIVES = ej.ROOT / "archives"


class EditionJournal(unittest.TestCase):
    def test_relance_sans_effet(self):
        page = (ARCHIVES / "2026-12-28.html").read_text(encoding="utf-8")
        une = ej.convertir(page, "2026-12-28")
        self.assertEqual(une, ej.convertir(une, "2026-12-28"))

    def test_podcast_lit_la_page(self):
        ed = gp.lire_edition(ARCHIVES / "2026-12-28.html")
        self.assertEqual([s["probabilite"] for s in ed["scenarios"]], ["25", "55", "20"])
        self.assertTrue(ed["question"] and ed["faits"] and ed["essentiel"])

    def test_marge_garde_tous_les_blocs(self):
        faits = [("texte", f"<p>t{i}</p>", 600) for i in range(5)] + [("note", "<div>n</div>", 400)]
        h = ej.marge(faits, '<div class="indicator">c</div>', "", "<dl><dt>m</dt></dl>")
        for bloc in ["t0", "t4", ">n<", ">c<", ">m<"]:
            self.assertEqual(h.count(bloc), 1)

    def test_apercu_a_la_racine(self):
        """L'aperçu de demain sort dans la présentation du site, avec des adresses depuis la racine ; le relancer ne change rien."""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "preview.html"
            f.write_text((ej.ROOT / "archives" / "2026-12-28.html").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(ej.apercu(f), 0)
            une = f.read_text(encoding="utf-8")
            self.assertNotIn('="../', une)
            self.assertEqual(ej.apercu(f), 0)
            self.assertEqual(f.read_text(encoding="utf-8"), une)

    def test_phrase_perdue_reperee(self):
        avant = "<main><p>Une première phrase. La seconde manque !</p><script>var x = 'rien';</script></main>"
        self.assertEqual(ej.manques(avant, "<main><p>Une première phrase.</p></main>"), ["La seconde manque !"])

    def test_coupe_entre_deux_phrases(self):
        p = "Un début. " + "<strong>Mot en gras.</strong> Puis une phrase assez longue pour compter dans la mesure. " * 6
        debut, suite = ej.debut_et_suite(p)
        self.assertEqual((debut + " " + suite).split(), p.split())
        self.assertEqual(debut.count("<strong>"), debut.count("</strong>"))
        self.assertTrue(suite)

    def test_graphique_en_barres_dessinees(self):
        svg = ('<div class="dc-chart-box"><p class="dc-chart-lead">T</p><svg aria-label="a"><text class="dc-bar-label">France</text>'
               '<rect class="dc-bar" width="200"></rect><text class="dc-bar-value">12 %</text></svg><p class="dc-chart-caption">S</p></div>')
        h = ej.graphique(ej.BeautifulSoup(svg, "html.parser").div)
        self.assertIn("width:70%", h)
        self.assertIn("France", h)

    def test_toutes_les_editions_semblables_converties(self):
        anciennes = [f.name for f in ARCHIVES.glob("20??-??-??.html") if "2026-08-12" <= f.stem <= "2026-12-28" and '<main class="ed">' not in f.read_text(encoding="utf-8")]
        self.assertEqual(anciennes, [])

    def test_eventail_vingt_traits(self):
        h = ej.eventail_trois([("Favorable", 35), ("Stable", 45), ("Dégradé", 20)])
        self.assertEqual(h.count("<path"), 20)


if __name__ == "__main__":
    unittest.main()
