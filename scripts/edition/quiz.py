#!/usr/bin/env python3
"""Page publique « Le quiz » (quiz.html) : dix questions tirées au hasard à chaque partie, sans compte et sans rien enregistrer.

Seulement des faits, jamais les scénarios (demande du propriétaire, 21 décembre 2026). Deux sortes de questions,
toutes tirées de ce que le site a déjà publié :
- le lexique (glossaire.html) : « Que désigne tel mot ? », quatre définitions au choix, seulement pour les mots
  qui reviennent souvent dans l'actualité (« pas des trucs introuvables », 21 décembre 2026) ;
- les chiffres-clés des éditions publiées depuis moins de deux semaines (editorial-previews/{date}.content.json) : la phrase de l'essentiel qui
  contient le chiffre, à compléter parmi le vrai chiffre et trois chiffres faux de même unité, nettement éloignés.
La banque est écrite dans la page ; le tirage, les réponses et le score se font dans le navigateur.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

import actualite as a

RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "quiz.html"
GLOSSAIRE = RACINE / "glossaire.html"
PREVIEWS = RACINE / "editorial-previews"
ARCHIVES = RACINE / "archives"
URL = "https://lesscenarios.fr/quiz.html"
TITRE = "Le quiz de l’actualité — Scénario"
DESCRIPTION = "Dix questions tirées au hasard sur les faits de l’actualité et ses mots : testez-vous, sans inscription."
EXCLUES = {"2026-10-02"}           # édition jamais reprise ailleurs sur le site
PAR_PARTIE = 10


def e(x) -> str:
    return html.escape(str(x), quote=True)


def texte(s: str) -> str:
    """Texte brut d'un fragment HTML (balises retirées, entités décodées, espaces resserrés)."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def questions_lexique(page: str) -> list[dict]:
    paires = re.findall(r'<dt class="lex-term">(.*?)</dt>\s*<dd class="lex-def">(.*?)</dd>', page, re.S)
    vus, sortie = set(), []
    for terme, definition in paires:
        t, d = texte(terme), texte(definition)
        if t and 20 <= len(d) <= 260 and t.lower() not in vus:
            vus.add(t.lower())
            sortie.append({"t": t, "d": d})
    return sortie


NOMBRE = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:,\d+)?")
MOIS = "janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre"
# Des faux chiffres nettement éloignés du vrai (ordre de grandeur, triple, tiers) : on peut raisonner, pas seulement se souvenir.
FACTEURS = (0.1, 10, 0.3, 3, 0.5, 2)
FAITS_JOURS = 14          # seulement les éditions récentes : des faits que le lecteur a pu voir passer
MOTS_MIN = 3              # un mot du lexique entre au quiz s'il revient dans au moins 3 éditions ou actualités
MOTS_EXCLUS = {"aura", "land", "majors", "franchise", "convention", "vox", "assurance"}      # sens trop ambigus hors contexte


def ecrire_nombre(v: float, decimales: int) -> str:
    t = f"{v:,.{decimales}f}".replace(",", "\u00a0").replace(".", ",")
    return t


def leurres(stat: str) -> list[str]:
    """Trois chiffres faux mais plausibles, même unité et même précision que le vrai (« 1,45 % » → « 0,73 % »…)."""
    m = NOMBRE.search(stat)
    brut = m.group(0)
    decimales = len(brut.split(",")[1]) if "," in brut else 0
    v = float(re.sub(r"[ \u00a0\u202f]", "", brut).replace(",", "."))
    pourcent = "%" in stat[m.end():m.end() + 3]
    sortie = []
    for f in FACTEURS:
        x = round(v * f, decimales)
        if x <= 0 or x == v or (pourcent and x >= 100):
            continue
        faux = stat[:m.start()] + ecrire_nombre(x, decimales) + stat[m.end():]
        if faux not in sortie and faux != stat:
            sortie.append(faux)
        if len(sortie) == 3:
            break
    return sortie


def questions_faits(aujourdhui: dt.date) -> list[dict]:
    """Un chiffre-clé par édition publiée (« phrase à retenir »), à retrouver dans la phrase de l'essentiel qui le contient."""
    sortie = []
    for f in sorted(PREVIEWS.glob("*.content.json")):
        jour = f.name.split(".")[0]
        try:
            date = dt.date.fromisoformat(jour)
        except ValueError:
            continue
        if jour in EXCLUES or date > aujourdhui or (aujourdhui - date).days >= FAITS_JOURS or not (ARCHIVES / f"{jour}.html").exists():
            continue
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stat = texte(c.get("phrase_a_retenir_stat") or "")
        if not stat or len(NOMBRE.findall(stat)) != 1 or re.search(MOIS, stat) or re.fullmatch(r"(19|20)\d\d", stat):
            continue
        for phrase in c.get("essentiel_box") or []:
            t = texte(phrase)
            i = t.find(stat)
            if i < 0 or t.endswith("?") or re.search(r"\d\s*(à|et|ou)\s*$", t[:i]):      # « de 3 à 5 ans » : la réponse serait ambiguë
                continue
            if re.search(r"sc[ée]nario|probab|d'ici 20\d\d", t, re.I):     # un fait, jamais une prévision ni un scénario
                continue
            faux = leurres(stat)
            if len(faux) == 3:
                sortie.append({"j": jour, "p": t[:i], "a": t[i + len(stat):], "o": [stat] + faux})
            break
    return sortie


def _plat(s: str) -> str:
    import unicodedata
    return " " + re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFD", (s or "").lower()).encode("ascii", "ignore").decode()) + " "


def textes_actualite() -> list[str]:
    """Textes où l'on compte les mots : toutes les éditions et les actualités de la semaine."""
    docs = [_plat(f.read_text(encoding="utf-8")) for f in PREVIEWS.glob("*.content.json")]
    try:
        act = json.loads((RACINE / "data" / "actualite.json").read_text(encoding="utf-8"))
        docs += [_plat((it.get("titre_fr") or it.get("titre") or "") + " " + (it.get("en_clair") or ""))
                 for items in (act.get("jours") or {}).values() for it in items]
    except (OSError, ValueError):
        pass
    return docs


def mots_courants(lex: list[dict], docs: list[str]) -> list[dict]:
    """Seulement les mots qui reviennent souvent dans l'actualité (inflation, OTAN, PIB…), pas les termes rares."""
    sortie = []
    for x in lex:
        t = _plat(x["t"]).strip()
        if len(t) < 3 or t in MOTS_EXCLUS:
            continue
        if sum(1 for d in docs if f" {t} " in d) >= MOTS_MIN:
            sortie.append(x)
    return sortie


def banque(aujourdhui: dt.date | None = None) -> dict:
    aujourdhui = aujourdhui or dt.date.today()
    lex = questions_lexique(GLOSSAIRE.read_text(encoding="utf-8")) if GLOSSAIRE.exists() else []
    lex = mots_courants(lex, textes_actualite())
    return {"lex": lex, "faits": questions_faits(aujourdhui)}


JS = """<script>
(function () {
  var B = JSON.parse(document.getElementById('quiz-banque').textContent), N = %d;
  var MOIS = ['janvier','février','mars','avril','mai','juin','juillet','août','septembre','octobre','novembre','décembre'];
  var zone = document.getElementById('quiz'), questions = [], k = 0, score = 0;
  function melange(t) { t = t.slice(); for (var i = t.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), x = t[i]; t[i] = t[j]; t[j] = x; } return t; }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function nb(s) { return esc(s).replace(/ ([:;?!%%»])/g, '\\u00a0$1').replace(/« /g, '«\\u00a0'); }
  function jour(d) { var p = d.split('-'); return (+p[2] === 1 ? '1er' : +p[2]) + ' ' + MOIS[+p[1] - 1] + ' ' + p[0]; }
  function lexique(item) {
    var autres = melange(B.lex.filter(function (x) { return x.t !== item.t; })).slice(0, 3);
    return { genre: 'Les mots de l’actu', texte: 'Que désigne « ' + item.t + ' » ?',
             choix: melange([{ l: item.d, ok: true }].concat(autres.map(function (x) { return { l: x.d }; }))),
             apres: '' };
  }
  function fait(item) {
    return { genre: 'L’actu · ' + jour(item.j), texte: 'Complétez : « ' + item.p + '…' + item.a + ' »',
             choix: melange(item.o.map(function (o, i) { return { l: o, ok: i === 0 }; })),
             apres: '<a href="archives/' + item.j + '.html">Lire l’édition du ' + jour(item.j) + ' →</a>' };
  }
  function tirer() {
    var nF = Math.min(B.faits.length, Math.floor(N / 2)), nLex = Math.min(B.lex.length, N - nF);
    return melange(melange(B.faits).slice(0, nF).map(fait).concat(melange(B.lex).slice(0, nLex).map(lexique)));
  }
  function haut() { if (zone.getBoundingClientRect().top < 0) zone.scrollIntoView({ block: 'start' }); }
  function afficher() {
    var q = questions[k];
    zone.innerHTML = '<p class="qz-cpt"><span>Question ' + (k + 1) + ' sur ' + questions.length + '</span><span>Score : ' + score + '</span></p>'
      + '<div class="qz-barre" aria-hidden="true"><span style="width:' + (100 * k / questions.length) + '%%"></span></div>'
      + '<p class="qz-genre">' + esc(q.genre) + '</p><h2 class="qz-q" tabindex="-1">' + nb(q.texte) + '</h2>'
      + '<div class="qz-choix">' + q.choix.map(function (c, i) { return '<button type="button" class="qz-c" data-i="' + i + '">' + nb(c.l) + '</button>'; }).join('') + '</div>'
      + '<div class="qz-suite" hidden></div>';
    zone.querySelector('.qz-q').focus({ preventScroll: true }); haut();
    Array.prototype.forEach.call(zone.querySelectorAll('.qz-c'), function (b) { b.addEventListener('click', function () { repondre(+b.getAttribute('data-i')); }); });
  }
  function repondre(i) {
    var q = questions[k], bons = q.choix[i].ok;
    if (bons) score++;
    Array.prototype.forEach.call(zone.querySelectorAll('.qz-c'), function (b, j) {
      b.disabled = true;
      var c = q.choix[j];
      if (c.ok) b.classList.add('qz-bon'); else if (j === i) b.classList.add('qz-faux');
    });
    var s = zone.querySelector('.qz-suite');
    s.hidden = false;
    s.innerHTML = '<p class="qz-verdict ' + (bons ? 'ok' : 'ko') + '" role="status">' + (bons ? 'Bonne réponse.' : 'Ce n’est pas ça.') + '</p>'
      + (q.apres ? '<p class="qz-plus">' + q.apres + '</p>' : '')
      + '<button type="button" class="qz-go">' + (k + 1 < questions.length ? 'Question suivante' : 'Voir mon score') + '</button>';
    var go = s.querySelector('.qz-go'); go.focus();
    go.addEventListener('click', function () { k++; if (k < questions.length) afficher(); else fin(); });
  }
  function fin() {
    var r = score / questions.length;
    var mot = r === 1 ? 'Sans faute.' : r >= .7 ? 'Très bien.' : r >= .4 ? 'Pas mal.' : 'Il reste de quoi apprendre.';
    zone.innerHTML = '<div class="qz-fin"><p class="qz-genre">Votre score</p><p class="qz-score"><b>' + score + '</b>/' + questions.length + '</p>'
      + '<p class="qz-mot">' + mot + '</p><button type="button" class="qz-go" id="qz-rejouer">Rejouer avec d’autres questions</button>'
      + '<p class="qz-plus"><a href="glossaire.html">Le lexique</a> · <a href="archives.html">Les éditions</a></p></div>';
    var b = document.getElementById('qz-rejouer'); b.focus({ preventScroll: true }); haut(); b.addEventListener('click', partie);
  }
  function partie() { questions = tirer(); k = 0; score = 0; afficher(); }
  document.getElementById('qz-start').addEventListener('click', partie);
})();
</script>""" % PAR_PARTIE

CSS = """
  .qz-z{ max-width:720px; scroll-margin-top:90px; }
  .qz-z .qz-plus a{ color:var(--gold); }
  .qz-intro p{ color:var(--paper-dim); line-height:1.55; margin:0 0 16px; }
  .qz-go{ font:inherit; font-weight:600; font-size:.95rem; color:#14110c; background:var(--gold); border:0; border-radius:999px; padding:11px 20px; cursor:pointer; }
  .qz-go:hover{ filter:brightness(1.08); }
  .qz-go:focus-visible, .qz-c:focus-visible{ outline:2px solid var(--gold); outline-offset:3px; }
  .qz-cpt{ display:flex; justify-content:space-between; margin:0 0 8px; font-family:"JetBrains Mono",monospace; font-size:.7rem; letter-spacing:.06em; text-transform:uppercase; color:var(--paper-dim); }
  .qz-barre{ height:4px; border-radius:2px; background:var(--surface-2,#1b1813); margin:0 0 22px; overflow:hidden; }
  .qz-barre span{ display:block; height:100%; background:var(--gold); transition:width .3s; }
  .qz-genre{ margin:0 0 6px; font-family:"JetBrains Mono",monospace; font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; color:var(--gold); }
  .qz-q{ margin:0 0 18px; font-family:"Fraunces",Georgia,serif; font-weight:600; font-size:1.3rem; line-height:1.35; color:var(--paper); outline:none; }
  .qz-choix{ display:grid; gap:10px; }
  .qz-c{ display:flex; justify-content:space-between; align-items:center; gap:12px; text-align:left; font:inherit; font-size:.95rem; line-height:1.45; color:var(--paper);
    background:var(--surface,#16130f); border:1px solid var(--hairline,rgba(255,255,255,.12)); border-radius:12px; padding:13px 16px; cursor:pointer; }
  .qz-c:hover:not(:disabled){ border-color:var(--gold); }
  .qz-c:disabled{ cursor:default; opacity:.6; }
  .qz-c.qz-bon{ opacity:1; border-color:#4caf7a; background:color-mix(in srgb,#4caf7a 14%,var(--surface,#16130f)); }
  .qz-c.qz-faux{ opacity:1; border-color:#d9574a; background:color-mix(in srgb,#d9574a 14%,var(--surface,#16130f)); }
  .qz-suite{ margin-top:18px; }
  .qz-verdict{ margin:0 0 6px; font-weight:600; } .qz-verdict.ok{ color:#6fcf97; } .qz-verdict.ko{ color:#ef8a7e; }
  .qz-plus{ margin:0 0 14px; color:var(--paper-dim); } .qz-plus a{ color:var(--gold); }
  .qz-fin{ text-align:center; padding:10px 0 20px; }
  .qz-score{ margin:4px 0; color:var(--paper-dim); font-family:"JetBrains Mono",monospace; }
  .qz-score b{ font-family:"Fraunces",Georgia,serif; font-size:3.4rem; color:var(--paper); }
  .qz-mot{ margin:0 0 18px; font-size:1.1rem; color:var(--paper); }
  @media (max-width:520px){ .qz-q{ font-size:1.15rem; } .qz-c{ padding:12px 14px; font-size:.92rem; } }
"""


def contenu(b: dict) -> str:
    donnees = json.dumps(b, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return "\n".join([
        '<main id="contenu">',
        '<section class="hero actu-hero"><div class="wrap">',
        '<p class="actu-label">Jeu</p>',
        "<h1>Le quiz de l’actualité</h1>",
        '<p class="actu-sous">Dix questions tirées au hasard. Sans inscription.</p>',
        "</div></section>",
        '<section class="actu-bloc"><div class="wrap qz-z" id="quiz" aria-live="polite">',
        '<div class="qz-intro"><p>Des faits et des chiffres tirés de nos éditions, et les mots de l’actualité. '
        'Chaque partie tire de nouvelles questions.</p>'
        '<button type="button" class="qz-go" id="qz-start">Commencer</button></div>',
        '<noscript><p>Le quiz a besoin de JavaScript.</p></noscript>',
        "</div></section>",
        "</main>",
        f'<script type="application/json" id="quiz-banque">{donnees}</script>',
        JS])


def json_ld() -> str:
    data = {"@context": "https://schema.org", "@type": "WebPage", "name": "Le quiz de l’actualité", "url": URL, "inLanguage": "fr",
            "description": DESCRIPTION, "isPartOf": {"@type": "WebSite", "name": "Scénario", "url": "https://lesscenarios.fr/"}}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def rendre_page(b: dict) -> str:
    page = a.GABARIT.read_text(encoding="utf-8")
    for cle, val in (("{{TITRE}}", TITRE), ("{{DESCRIPTION}}", DESCRIPTION), ("{{URL}}", URL)):
        page = page.replace(cle, e(val))
    page = page.replace("{{CSS_PAGE}}", a.CSS_PAGE + CSS).replace("{{JSONLD}}", json_ld())
    return page.replace("{{CONTENU}}", contenu(b))


def maj_sitemap(texte_: str, jour: str) -> str:
    if f"<loc>{URL}</loc>" in texte_:
        return re.sub(r"(<loc>" + re.escape(URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
                      lambda m: m.group(1) + jour + m.group(2), texte_, count=1)
    entree = f"  <url>\n    <loc>{URL}</loc>\n    <lastmod>{jour}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.4</priority>\n  </url>\n"
    return texte_.replace("</urlset>", entree + "</urlset>", 1)


def ecrire(jour: str) -> None:
    SORTIE.write_text(rendre_page(banque(dt.date.fromisoformat(jour))), encoding="utf-8")
    if a.SITEMAP.exists():
        a.SITEMAP.write_text(maj_sitemap(a.SITEMAP.read_text(encoding="utf-8"), jour), encoding="utf-8")


if __name__ == "__main__":
    ecrire(dt.date.today().isoformat())
