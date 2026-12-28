#!/usr/bin/env python3
"""Reconstruit l'accueil (index.html) avec l'édition déjà en ligne : après un changement de présentation, sans refaire d'édition.

Usage : python3 scripts/edition/refaire_accueil.py"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_html as b  # noqa: E402

RACINE = Path(__file__).resolve().parents[2]


def main() -> None:
    index = RACINE / "index.html"
    shell = b.extract_shell(index.read_text(encoding="utf-8"))
    jour = max(m.group(1) for p in (RACINE / "archives").glob("*.html") if (m := re.fullmatch(r"(\d{4}-\d\d-\d\d)", p.stem)))
    index.write_text(b.assemble_home_page(shell, jour, shell["edition_number"], RACINE, theme_link_base="themes/"), encoding="utf-8")
    print(f"index.html reconstruit (édition du {jour}, N°{shell['edition_number']})")


if __name__ == "__main__":
    main()
