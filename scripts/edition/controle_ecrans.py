"""Contrôle final des écrans : accueil, fil, « On rembobine » et Climat disent-ils la même chose ? (demande du propriétaire, 25 décembre 2026)

Il relit les pages réellement écrites, sans réutiliser le tri qui les a produites : une erreur de tri ne peut donc pas se valider elle-même.
Appelé à la fin de chaque passage (actualite.py) ; chaque écart devient une alerte du tableau de bord. Ne bloque jamais, ne corrige rien, ne coûte rien.

Usage : python3 scripts/edition/controle_ecrans.py"""
from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMUNS = 3                      # mots importants en commun : deux titres racontent la même histoire
BANALS = {"dans", "pour", "avec", "sans", "selon", "apres", "avant", "contre", "entre", "leur", "leurs", "cette", "plus", "moins", "sont", "etre", "elle",
          "elles", "tres", "alors", "nouveau", "nouvelle", "nouveaux", "nouvelles", "fait", "font", "mort", "morts", "blesse", "blesses", "victime",
          "victimes", "disparus", "etats", "unis", "etatsunis"}


def texte(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h or ""))).strip()


def mots(titre: str) -> set[str]:
    titre = re.sub(r"(?<=\w)-(?=[A-ZÀ-Ý])", "", titre)          # un lieu composé (« Seine-Saint-Denis ») compte pour un mot
    t = unicodedata.normalize("NFD", titre.lower()).encode("ascii", "ignore").decode()
    return {m for m in re.findall(r"[a-z0-9]{4,}", t) if m not in BANALS}


def repetitions(titres: list[str]) -> list[tuple[str, str]]:
    return [(x, y) for n, x in enumerate(titres) for y in titres[n + 1:] if len(mots(x) & mots(y)) >= COMMUNS]


def _note(h: str, motif: str) -> int | None:
    m = re.search(motif, h, re.S)
    return int(m.group(1)) if m else None


def controler(accueil: str, fil: str, climat: str) -> list[str]:
    """Les écarts entre les trois pages, en français simple. Liste vide : tout concorde."""
    ecarts = []
    # 1. L'accueil : ses cartes, sans répétition, et chaque lien arrive sur une carte du fil.
    bloc = re.search(r'<ol class="ach-liste">(.*?)</ol>', accueil, re.S)
    cartes = [(re.search(r'href="([^"]*)"', li).group(1), texte(re.search(r'<span class="ach-titre">(.*?)</span>', li, re.S).group(1)))
              for li in re.findall(r"<li>.*?</li>", bloc.group(1) if bloc else "", re.S)]
    if not cartes:
        ecarts.append("Accueil : aucune actualité affichée")
    ecarts += [f"Accueil, même histoire deux fois : « {x[:50]} » et « {y[:50]} »" for x, y in repetitions([t for _, t in cartes])]
    ancres = set(re.findall(r'\bid="(n-[^"]+)"', fil))
    for page, h in (("Accueil", accueil), ("Climat", climat)):
        perdus = {x for x in re.findall(r'href="actualite\.html#(n-[^"]+)"', h) if x not in ancres}
        ecarts += [f"{page} : lien vers une actualité absente du fil ({x[:60]})" for x in sorted(perdus)]
    # Nos décryptages : proposés sur l'accueil, ils le sont aussi dans L'actualité (1er janvier 2027 : le propriétaire cliquait sans y arriver).
    decryptages = lambda h: set(re.findall(r'href="(decryptages/[^"#]+)', h))
    ecarts += [f"L'actualité : il manque le lien vers notre décryptage proposé sur l'accueil ({x[12:72]})" for x in sorted(decryptages(bloc.group(1) if bloc else "") - decryptages(fil))]
    tete = [u.partition("#n-")[2] for u, _ in cartes if "#n-" in u]          # une carte peut mener à notre décryptage : hors comparaison
    # 2. Le fil commence par les actualités de l'accueil, dans le même ordre.
    ids_fil = re.findall(r'<article class="fl(?! fl-maison)[^>]*\bid="n-([^"]+)"', fil)
    if [i for i in ids_fil if i in tete] != tete:
        ecarts.append("Fil : les actualités de l'accueil n'y sont pas dans le même ordre")
    elif tete and len(tete) == len(cartes) and ids_fil[:len(tete)] != tete:
        ecarts.append("Fil : il ne commence pas par les actualités de l'accueil")
    # 3. « On rembobine » les contient toutes, dans le même ordre, sans répétition un même jour.
    modele = (re.search(r'<template id="liste-semaine">(.*?)</template>', fil, re.S) or [None, ""])[1]
    lecteur = [(re.search(r'data-id="([^"]*)"', c)[1], re.search(r'data-date="([^"]*)"', c)[1], "data-tete=" in c[:60], texte(re.search(r'<h3 class="nw-titre">(.*?)</h3>', c, re.S)[1]))
               for c in re.findall(r"<article .*?</article>", modele, re.S) if "data-maison" not in c]
    for i in tete:
        if not any(x[0] == i and x[2] for x in lecteur):
            ecarts.append(f"On rembobine : il manque une actualité de l'accueil ({i[:60]})")
    if [x[0] for x in lecteur if x[0] in tete] != [i for i in tete if any(x[0] == i for x in lecteur)]:
        ecarts.append("On rembobine : l'ordre diffère de celui de l'accueil")
    for jour in sorted({x[1] for x in lecteur}, reverse=True):
        ecarts += [f"On rembobine, {jour}, même histoire deux fois : « {x[:50]} » et « {y[:50]} »" for x, y in repetitions([x[3] for x in lecteur if x[1] == jour])]
    # Nos articles des jours montrés y sont aussi (25 décembre 2026 : ils n'étaient que dans le fil).
    montres = {x[1] for x in lecteur}
    for nom, jour in re.findall(r'<article class="fl fl-maison" id="n-dc-([^"]+)" data-date="([^"]+)"', fil):
        if jour in montres and f'data-id="dc-{nom}"' not in modele:
            ecarts.append(f"On rembobine : il manque notre article « {nom[:60]} »")
    # 4. La même note partout.
    donnees = re.search(r'<script type="application/json" id="climat-jours">(.*?)</script>', fil, re.S)
    jours = json.loads(donnees[1]) if donnees else {}
    dernier = jours[max(jours)] if jours else {}
    notes = {"accueil": _note(accueil, r'class="mh-gen">.*?<b>(\d+)<'), "Météo": _note(climat, r'class="cl-jours"><div><b>(\d+)<'),
             "On rembobine": (dernier["s"] + 5) // 10 if dernier else None}
    connues = {k: v for k, v in notes.items() if v is not None}
    if len(set(connues.values())) > 1:
        ecarts.append("Note du jour différente selon l'écran : " + ", ".join(f"{k} {v}" for k, v in connues.items()))
    if cartes and dernier and notes["Météo"] is not None and notes["accueil"] is None:
        ecarts.append("Accueil : la note du jour est introuvable")
    par_domaine = {texte(n): (i, int(g)) for n, i, g in re.findall(
        r'<a class="mh-t"[^>]*><strong>(.*?)</strong><span class="mh-i"[^>]*data-temps="([^"]*)".*?<b>(\d+)<', accueil, re.S)}
    for d in dernier.get("d") or []:
        if len(d) > 2 and d[0] in par_domaine and par_domaine[d[0]][1] != d[2]:
            ecarts.append(f"Note « {d[0]} » : {par_domaine[d[0]][1]} à l'accueil, {d[2]} dans On rembobine")
    # Le temps correspond à la note affichée, sur l'accueil et dans « On rembobine ».
    temps = list(par_domaine.values()) + [(d[1], d[2]) for d in dernier.get("d") or [] if len(d) > 2]
    ecarts += sorted({f"Le temps ne correspond pas à la note : {i} pour {g}/10" for i, g in temps
                      if i != ("⛈️" if g < 3 else "🌧️" if g < 5 else "⛅" if g < 6 else "🌤️" if g < 8 else "☀️")})
    # 5. La première actualité de l'accueil figure dans la météo du jour, si elle compte dans le score.
    #    Si la première carte mène à notre décryptage, c'est lui la tête : rien à comparer (27 décembre 2026).
    premiere = next((c for c in re.findall(r"<article .*?</article>", modele, re.S) if tete and "#n-" in cartes[0][0] and f'data-id="{tete[0]}"' in c), "")
    if re.search(r'class="nw-rk rk-(?:on|off|n)"', premiere):
        titre = texte(re.search(r'<h3 class="nw-titre">(.*?)</h3>', premiere, re.S)[1])
        serre = lambda t: re.sub(r"\W", "", t)
        from reseaux import meme_affaire
        hier = jours[sorted(jours)[-2]].get("f") or [] if len(jours) > 1 else []      # déjà citée la veille : elle laisse sa place (climat.calculer)
        if serre(titre) not in {serre(f[0]) for f in dernier.get("f") or []} and not any(meme_affaire(titre, f[0]) for f in hier):
            ecarts.append(f"Météo du jour : la première actualité de l'accueil n'y est pas (« {titre[:60]} »)")
    return ecarts


def des_fichiers(racine: Path = ROOT) -> list[str]:
    accueil, fil, climat = ((racine / f).read_text(encoding="utf-8") for f in ("index.html", "actualite.html", "climat.html"))
    morts = {x for x in re.findall(r'href="((?:decryptages|archives|dossiers)/[^"#?]+\.html)', accueil + fil) if not (racine / x).exists()}
    return controler(accueil, fil, climat) + [f"Lien vers une page qui n'existe pas ({x})" for x in sorted(morts)]


if __name__ == "__main__":
    trouves = des_fichiers()
    print("\n".join(trouves) or "Écrans cohérents")
    sys.exit(bool(trouves))
