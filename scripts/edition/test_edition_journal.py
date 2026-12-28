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

    def test_eventail_vingt_traits(self):
        h = ej.eventail_trois([("Favorable", 35), ("Stable", 45), ("Dégradé", 20)])
        self.assertEqual(h.count("<path"), 20)


if __name__ == "__main__":
    unittest.main()
