#!/usr/bin/env python3
"""Vérifie que chaque page de suivi a une section « timeline » dont les <div> sont équilibrés.

Un <div> fermé en trop ferme le conteneur de la page : la version suivante s'affiche alors
collée au bord de l'écran, hors marges (cas réel du 9 octobre 2026 sur « Taux : marche arrière »).

    python3 -m unittest scripts/detection/test_suivi_pages.py
"""
import re
import unittest
from pathlib import Path

SUIVI = Path(__file__).resolve().parents[2] / "suivi"


class TestSuiviPages(unittest.TestCase):
    def test_timeline_equilibree(self):
        pages = sorted(SUIVI.glob("[!_]*.html"))
        self.assertTrue(pages)
        for page in pages:
            texte = page.read_text(encoding="utf-8")
            debut = texte.index('<section class="timeline">')
            fin = texte.index("\n  </div>\n</section>\n</main>") + len("\n  </div>\n</section>")
            segment = texte[debut:fin]
            ouverts = len(re.findall(r"<div\b", segment))
            fermes = len(re.findall(r"</div>", segment))
            self.assertEqual(ouverts, fermes, f"{page.name} : {ouverts} <div> ouverts, {fermes} fermés dans la timeline")

    def test_chaque_version_dans_le_conteneur(self):
        """Chaque .version doit rester à l'intérieur du <div class="wrap"> de la timeline."""
        for page in sorted(SUIVI.glob("[!_]*.html")):
            texte = page.read_text(encoding="utf-8")
            segment = texte[texte.index('<section class="timeline">'):texte.index("\n  </div>\n</section>\n</main>") + len("\n  </div>\n</section>")]
            profondeur = 0
            for ligne in segment.split("\n"):
                if 'class="version' in ligne and 'class="version-' not in ligne:
                    self.assertGreaterEqual(profondeur, 1, f"{page.name} : une version sort du conteneur")
                profondeur += len(re.findall(r"<div\b", ligne)) - len(re.findall(r"</div>", ligne))

    def test_une_mise_a_jour_garde_la_presentation(self):
        """Une version ajoutée par le générateur s'insère dans la page, sans émoji ni flèche."""
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import generate_suivi_update as g
        page = (SUIVI / "iran-usa.html").read_text(encoding="utf-8")
        bloc = ('    <div class="version is-update">\n<span class="version-tag">V9 — Mise à jour</span>'
                'Détails <span class="version-toggle-icon" aria-hidden="true">▾</span><p>🔥 Texte <a href="x">Source ↗</a></p></div>\n')
        apres = g.insert_update_into_suivi(page, bloc, {"label": "V9", "date": "1 janv.", "favorable": 1, "stable": 2, "degrade": 97})
        self.assertIn("V9 — Mise à jour", apres)
        self.assertIn('label: "V9"', apres)
        for signe in ("🔥", "▾", "↗"):
            self.assertNotIn(signe, apres.split('class="timeline"')[1].split("</section>")[0])
        self.assertEqual(apres.count("suivi-statut:js:start"), 1)


if __name__ == "__main__":
    unittest.main()
