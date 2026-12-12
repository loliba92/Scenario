"""Typographie française pour les images : une espace insécable avant « : ; ? ! » et à l'intérieur des guillemets,
pour qu'un retour à la ligne ne laisse jamais un signe seul en début de ligne."""
import re

NBSP = " "
_AVANT = re.compile(r"(?<=\S)[  ]+([:;?!»])")
_GUILLEMET = re.compile(r"(«)[  ]+")


def fr(texte: str) -> str:
    """Remplace l'espace avant : ; ? ! » (et après «) par une espace insécable."""
    if not texte:
        return texte
    return _GUILLEMET.sub("\\1" + NBSP, _AVANT.sub(NBSP + "\\1", texte))
