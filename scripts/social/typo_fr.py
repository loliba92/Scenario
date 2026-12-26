"""Typographie française pour les images : une espace insécable avant « : ; ? ! » et à l'intérieur des guillemets,
pour qu'un retour à la ligne ne laisse jamais un signe seul en début de ligne."""
import re

NBSP = " "
_AVANT = re.compile(r"(?<=\S)[  ]+([:;?!»])")
_GUILLEMET = re.compile(r"(«)[  ]+")
_MILLIERS = re.compile("(?<=\\d)[\u00a0\u202f ](?=\\d{3}(?!\\d))")     # « 3 000 » ne se coupe jamais entre deux lignes


def fr(texte: str) -> str:
    """Remplace l'espace avant : ; ? ! » (et après «) et celle des milliers (3 000) par une espace insécable."""
    if not texte:
        return texte
    texte = re.sub(r"(?<=[^\W_])([:;?])(?=\s|$)", NBSP + "\\1", texte)          # « Tchad: au moins » : l'espace oubliée est ajoutée
    texte = _MILLIERS.sub(NBSP, texte)
    return _GUILLEMET.sub("\\1" + NBSP, _AVANT.sub(NBSP + "\\1", texte))
