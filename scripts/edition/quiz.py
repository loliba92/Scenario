#!/usr/bin/env python3
"""Page publique « Le quiz » (quiz.html) : dix questions tirées au hasard à chaque partie, sans compte et sans rien enregistrer.

Seulement des faits, jamais les scénarios ni un chiffre ou une date à retenir (demandes du propriétaire, 21 et
22 décembre 2026) :
- « L'actu » (8 questions sur 10) : qui, où, quoi, rédigées et vérifiées chaque jour par quiz_ia.py (data/quiz.json) ;
- « Les mots de l'actu » (2 sur 10) : « Que désigne tel mot ? », pour les mots du lexique qui reviennent souvent.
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
DESCRIPTION = "Dix questions au hasard sur les faits marquants de l’actualité récente : testez-vous, sans inscription."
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


MOTS_MIN = 3              # un mot du lexique entre au quiz s'il revient dans au moins 3 éditions ou actualités
MOTS_EXCLUS = {"aura", "land", "majors", "franchise", "convention", "vox", "assurance"}      # sens trop ambigus hors contexte
ACTU_MIN = 5             # en dessous, pas de nouvelle partie : on ne repose pas les mêmes questions
LEXIQUE_MAX = 2           # au plus deux questions de vocabulaire par partie : l'essentiel, ce sont les questions d'actualité


def questions_actu() -> list[dict]:
    """Questions rédigées et vérifiées par quiz_ia.py (data/quiz.json)."""
    try:
        qs = json.loads((RACINE / "data" / "quiz.json").read_text(encoding="utf-8")).get("questions") or []
    except (OSError, ValueError):
        return []
    return [{"q": q["q"], "c": q["c"], "b": q["b"], "x": q.get("x", ""), "l": q.get("lien", ""), "j": q.get("jour", ""), "n": q.get("n") or 1, "s": q.get("s", "")}
            for q in qs if isinstance(q.get("c"), list) and len(q["c"]) == 4 and q.get("b") in (0, 1, 2, 3)]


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
    return {"lex": lex, "actu": questions_actu()}


JS = """<script>
(function () {
  var B = JSON.parse(document.getElementById('quiz-banque').textContent), N = %d, LEX = %d, MIN_A = %d;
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
  function actu(item) {
    var ok = item.c[item.b];
    return { genre: 'L’actu', texte: item.q, sujet: item.s || '',
             choix: melange(item.c.map(function (c) { return { l: c, ok: c === ok }; })),
             apres: esc(item.x) + (item.l ? ' <a href="' + esc(item.l) + '">En savoir plus →</a>' : '') };
  }
  // Trois niveaux (22 décembre 2026). Aucune question ne revient pendant la visite : chaque partie prend dans ce qui reste
  // du niveau choisi, les questions du jour d'abord.
  var NOMS = { 1: 'Facile', 2: 'Moyen', 3: 'Difficile' }, niveau = 1, resteA = { 1: [], 2: [], 3: [] }, resteL = melange(B.lex.slice());
  [1, 2, 3].forEach(function (n) {
    var jours = {};
    B.actu.forEach(function (q) { if (q.n === n) (jours[q.j] = jours[q.j] || []).push(q); });
    Object.keys(jours).sort().reverse().forEach(function (j) { resteA[n] = resteA[n].concat(melange(jours[j])); });
  });
  function encore(n) { return resteA[n].length >= MIN_A; }
  function tirer() {
    var r = resteA[niveau], nA = Math.min(r.length, N - LEX), nL = Math.min(resteL.length, N - nA);
    return melange(r.splice(0, nA).map(actu).concat(resteL.splice(0, nL).map(lexique)));
  }
  function choixNiveau(titre) {
    return '<div class="qz-niv"><p class="qz-genre">' + titre + '</p><div class="qz-niv-b">' + [1, 2, 3].map(function (n) {
      var ok = encore(n);
      return '<button type="button" class="qz-n' + (n === niveau ? ' qz-n-on' : '') + '" data-n="' + n + '"' + (ok ? '' : ' disabled') + '>'
        + '<b>' + NOMS[n] + '</b><small>' + (ok ? DESC[n] : 'Revenez demain') + '</small></button>';
    }).join('') + '</div></div>';
  }
  var DESC = { 1: 'Le fait principal', 2: 'Les acteurs et les lieux', 3: 'Le contexte et les enjeux' };
  function brancherNiveaux() {
    Array.prototype.forEach.call(zone.querySelectorAll('.qz-n'), function (b) {
      b.addEventListener('click', function () { niveau = +b.getAttribute('data-n'); partie(); });
    });
  }
  function haut() { if (zone.getBoundingClientRect().top < 0) zone.scrollIntoView({ block: 'start' }); }
  function afficher() {
    var q = questions[k];
    zone.innerHTML = '<p class="qz-cpt"><span>Question ' + (k + 1) + ' sur ' + questions.length + '</span><span>Score : ' + score + '</span></p>'
      + '<div class="qz-barre" aria-hidden="true"><span style="width:' + (100 * k / questions.length) + '%%"></span></div>'
      + '<p class="qz-genre">' + esc(q.genre) + (q.genre === 'L’actu' ? ' · ' + NOMS[niveau] : '') + '</p>'
      + (q.sujet ? '<p class="qz-sujet">À propos de\u00a0: ' + nb(q.sujet) + '</p>' : '') + '<h2 class="qz-q" tabindex="-1">' + nb(q.texte) + '</h2>'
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
    var r = score / questions.length;  // la note partagée dit le niveau
    var mot = r === 1 ? 'Sans faute.' : r >= .7 ? 'Très bien.' : r >= .4 ? 'Pas mal.' : 'Il reste de quoi apprendre.';
    zone.innerHTML = '<div class="qz-fin"><p class="qz-genre">Votre score</p><p class="qz-score"><b>' + score + '</b>/' + questions.length + '</p>'
      + '<p class="qz-mot">' + mot + '</p>' + (encore(niveau) ? '<button type="button" class="qz-go" id="qz-rejouer">Rejouer au niveau ' + NOMS[niveau].toLowerCase() + '</button>'
        : '<p class="qz-plus" id="qz-rejouer" tabindex="-1">Vous avez vu toutes les questions de ce niveau. De nouvelles arrivent dans la journée.</p>')
      + choixNiveau('Changer de niveau')
      + partage(score + '/' + questions.length + ' au niveau ' + NOMS[niveau].toLowerCase())
      + '<p class="qz-plus"><a href="glossaire.html">Le lexique</a> · <a href="archives.html">Les éditions</a></p></div>';
    var b = document.getElementById('qz-rejouer'); b.focus({ preventScroll: true }); haut(); if (b.tagName === 'BUTTON') b.addEventListener('click', partie);
    brancherNiveaux();
    var pb = document.getElementById('qz-partager');
    pb.addEventListener('click', function () {
      var t = pb.getAttribute('data-texte'), u = 'https://lesscenarios.fr/quiz.html';
      if (navigator.share) { navigator.share({ title: 'Le quiz de l’actualité', text: t, url: u }).catch(function () {}); return; }
      if (navigator.clipboard) navigator.clipboard.writeText(t + ' ' + u).then(function () { pb.textContent = 'Lien copié'; });
    });
  }
  function partage(note) {               // la note seulement : ni les questions ni les réponses
    var t = 'J’ai eu ' + note + ' au quiz de l’actualité de Scénario. Et vous\u00a0?', u = encodeURIComponent('https://lesscenarios.fr/quiz.html'), e = encodeURIComponent(t);
    var liens = [['X', 'https://x.com/intent/post?text=' + e + '&url=' + u], ['Bluesky', 'https://bsky.app/intent/compose?text=' + e + '%%20' + u],
                 ['Facebook', 'https://www.facebook.com/sharer/sharer.php?u=' + u], ['LinkedIn', 'https://www.linkedin.com/sharing/share-offsite/?url=' + u],
                 ['WhatsApp', 'https://wa.me/?text=' + e + '%%20' + u]];
    return '<div class="qz-partage"><p class="qz-genre">Partager ma note</p><div class="qz-res">'
      + '<button type="button" class="qz-r" id="qz-partager" data-texte="' + esc(t) + '">Partager</button>'
      + liens.map(function (l) { return '<a class="qz-r" target="_blank" rel="noopener" href="' + l[1] + '">' + l[0] + '</a>'; }).join('') + '</div></div>';
  }
  function partie() { questions = tirer(); k = 0; score = 0; afficher(); }
  document.getElementById('qz-depart').innerHTML = choixNiveau('Choisissez votre niveau');
  brancherNiveaux();
})();
</script>""" % (PAR_PARTIE, LEXIQUE_MAX, ACTU_MIN)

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
  .qz-partage{ margin:24px 0 16px; }
  .qz-sujet{ margin:0 0 8px; color:var(--paper-dim); font-size:.9rem; line-height:1.45; }
  .qz-niv{ margin:6px 0 4px; } .qz-fin .qz-niv{ margin-top:24px; }
  .qz-niv-b{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
  .qz-n{ font:inherit; display:flex; flex-direction:column; gap:4px; align-items:flex-start; text-align:left; color:var(--paper); cursor:pointer;
    background:var(--surface,#16130f); border:1px solid var(--hairline,rgba(255,255,255,.12)); border-radius:12px; padding:13px 14px; }
  .qz-fin .qz-n{ align-items:center; text-align:center; }
  .qz-n b{ font-family:"Fraunces",Georgia,serif; font-size:1.05rem; } .qz-n small{ color:var(--paper-dim); font-size:.8rem; line-height:1.35; }
  .qz-n:hover:not(:disabled){ border-color:var(--gold); } .qz-n:disabled{ opacity:.45; cursor:default; }
  .qz-n:focus-visible{ outline:2px solid var(--gold); outline-offset:3px; }
  @media (max-width:520px){ .qz-niv-b{ grid-template-columns:1fr; } .qz-n{ flex-direction:row; justify-content:space-between; align-items:baseline; } .qz-fin .qz-n{ align-items:baseline; } }
  .qz-res{ display:flex; flex-wrap:wrap; justify-content:center; gap:8px; }
  .qz-r{ font:inherit; font-family:"JetBrains Mono",monospace; font-size:.72rem; letter-spacing:.06em; text-transform:uppercase; color:var(--gold);
    background:none; border:1px solid var(--gold); border-radius:999px; padding:8px 14px; cursor:pointer; text-decoration:none; }
  .qz-r:hover{ background:color-mix(in srgb,var(--gold) 12%,transparent); }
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
        '<div class="qz-intro"><p>Des questions sur les actualités importantes des derniers jours, à trois niveaux, '
        'et quelques mots à connaître. Chaque partie tire de nouvelles questions.</p>'
        '<div id="qz-depart"></div></div>',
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
