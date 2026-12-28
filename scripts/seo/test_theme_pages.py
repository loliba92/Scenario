#!/usr/bin/env python3
"""Tests des pages matières et de « Tous les scénarios » (generate_theme_pages.py, generate_archives_table.py)."""
import re
import unittest

import generate_theme_pages as g

gat = g.gat


def art(date, titre, **kw):
    return {"iso_date": date, "title": titre, "question": "Une question « ouverte » ?", "scenario_kind": "stable", "scenario_pct": 55,
            "scenario_title": "La situation reste stable", "domain": "international", "revised_on": None, "suivi_slug": None, "suivi_title": None, **kw}


class Lignes(unittest.TestCase):
    def test_ligne_relue_par_les_autres_programmes(self):
        h = gat.render_table_row(art("2026-09-28", "Un titre"))
        m = re.search(r'<tr data-domain="([^"]*)"[^>]*data-date="([^"]*)"[^>]*>.*?<a href="archives/[^"]*\.html" title="([^"]*)">([^<]*)</a>', h, re.S)
        self.assertEqual((m[1], m[2], m[4]), ("international", "2026-09-28", "Un titre"))
        self.assertIn("28 septembre · ", h)
        self.assertIn("La situation reste stable, à\u00a055\u00a0%", h)

    def test_question_identique_au_titre_masquee(self):
        self.assertNotIn("card-q", gat.render_table_row(art("2026-09-28", "Tiendra-t-il ?", question="Tiendra-t-il ?")))

    def test_un_bloc_par_mois_le_premier_ouvert(self):
        h = gat.par_mois([art("2026-12-02", "A"), art("2026-12-01", "B"), art("2026-11-30", "C")])
        self.assertEqual((h.count("<details"), h.count("data-groupe open")), (2, 1))
        self.assertIn("1er décembre", h)
        self.assertIn("Novembre 2026", h)


class PageMatiere(unittest.TestCase):
    def test_liens_un_cran_plus_haut_et_matiere_courante(self):
        arts = [art("2026-09-28", "A"), art("2026-09-21", "B")]
        h = g.render_page(g.DOMAINS[2], arts, arts)
        self.assertNotRegex(h, r'(?:src|href)="(?:assets|archives|themes)/')
        self.assertIn('href="../themes/international.html" aria-current="page"', h)
        self.assertEqual(h.count(" data-item"), 2)


if __name__ == "__main__":
    unittest.main()
