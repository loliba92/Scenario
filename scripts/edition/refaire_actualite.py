#!/usr/bin/env python3
"""Réécrit L'actualité, son flux, « Monde et culture » et l'accueil avec les nouvelles déjà enregistrées : aucun modèle, aucune recherche, donc gratuit.
Sert après la parution d'un décryptage entre deux passages (30 décembre 2026).

Usage : python3 scripts/edition/refaire_actualite.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import actualite_diffusion as diffusion  # noqa: E402
import culture  # noqa: E402


def main() -> None:
    donnees = json.loads(a.HISTORIQUE.read_text(encoding="utf-8"))
    histo, registre = a.classer_themes(donnees, avec_modele=False, ecrire=False)
    a.SORTIE.write_text(a.typo_page(a.rendre_page(donnees, histo, registre)), encoding="utf-8")
    diffusion.ecrire_flux(donnees)
    diffusion.mettre_a_jour_accueil(donnees)
    culture.ecrire(donnees)
    print("L'actualité et l'accueil réécrits")


if __name__ == "__main__":
    main()
