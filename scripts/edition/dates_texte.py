#!/usr/bin/env python3
"""Contrôle des dates par le calcul, sans modèle (propriétaire, 31 décembre 2026 : une taxe « en vigueur depuis le 1er janvier »… la veille du
1er janvier). Un modèle se trompe de jour, le calendrier jamais. Trois fautes, et seulement celles qui sont sûres :
1. un jour à venir écrit comme déjà commencé ; 2. un jour passé écrit comme à venir ; 3. un jour de la semaine qui ne va pas avec sa date.
Servi à L'actualité, aux réseaux, aux décryptages et au contrôle du soir."""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

MOIS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
DATE = rf"(?:(?P<sem>{'|'.join(JOURS)}) )?(?P<j>\d{{1,2}})(?:er)? (?P<m>{'|'.join(MOIS)})(?: (?P<a>\d{{4}}))?\b"
DEJA = r"(?:depuis|en place depuis|en vigueur depuis)(?: le| ce| la nuit du)? "
ENTREE = re.compile(r"\b(?:est|sont) (?:deja )?(?:entree?s? en vigueur|en vigueur|appliquee?s?)\b[^.,;:]{0,25}?\ble " + DATE)
FUTUR = (r"\b(?:prevue?s? (?:le|ce|pour le|au)|(?:aura|auront) lieu(?: le| ce)?|(?:tiendra|debutera|commencera|ouvrira|entrera en vigueur|fermera|votera|sera jugee?|sortira|rendra)"
         r"\b(?: [^ .,;:]+){0,5}?(?: le| ce)?) ")
AVANT = re.compile(r"\b(?:etai(?:t|ent)|avai(?:t|ent)|initialement|d'abord|dont)\b(?: [^ .;:]+){0,4} $")      # « était prévu le 24 » : un rappel, pas une faute


def aujourdhui() -> dt.date:
    return dt.datetime.now(ZoneInfo("Europe/Paris")).date()


def simple(texte: str) -> str:
    t = unicodedata.normalize("NFD", (texte or "").lower().replace("’", "'"))
    return re.sub(r"\s+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def jour_de(m: re.Match, repere: dt.date) -> dt.date | None:
    """La date écrite ; sans année, la plus proche du jour où le texte est lu."""
    try:
        if m["a"]:
            return dt.date(int(m["a"]), MOIS.index(m["m"]) + 1, int(m["j"]))
        return min((dt.date(repere.year + k, MOIS.index(m["m"]) + 1, int(m["j"])) for k in (-1, 0, 1)), key=lambda d: abs((d - repere).days))
    except ValueError:              # 31 avril, ou 29 février d'une année ordinaire
        return None


def en_clair(d: dt.date) -> str:
    noms = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
    return f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {noms[d.month - 1]} {d.year}"


def defauts(texte: str, jour: dt.date | None = None) -> list[str]:
    """Les fautes de date d'un texte lu le `jour`, en phrases simples (elles servent de consigne à la réécriture). Liste vide : rien à redire."""
    jour = jour or aujourdhui()
    t, pb = simple(texte), []
    for m in [*re.finditer(r"\b" + DEJA + DATE, t), *ENTREE.finditer(t)]:
        d = jour_de(m, jour)
        if d and d > jour:
            pb.append(f"« {m[0]} » : ce jour n'est pas encore arrivé (nous sommes le {en_clair(jour)}), écris-le au futur.")
    for m in re.finditer(FUTUR + DATE, t):
        d = jour_de(m, jour)
        if d and d < jour and not AVANT.search(t[:m.start()]):
            pb.append(f"« {m[0]} » : ce jour est déjà passé (nous sommes le {en_clair(jour)}), écris-le au passé.")
    for m in re.finditer(r"\b" + DATE, t):
        d = jour_de(m, jour)
        if d and m["sem"] and JOURS[d.weekday()] != m["sem"]:
            pb.append(f"« {m[0]} » : ce jour-là est un {JOURS[d.weekday()]}, corrige ou n'écris que la date.")
        elif d is None:
            pb.append(f"« {m[0]} » : cette date n'existe pas.")
    return list(dict.fromkeys(pb))
