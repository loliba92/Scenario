// Captures du site et cartes (1080 x 1350) pour l'annonce du nouveau design (30 décembre 2026) : de vraies pages, avec les photos de notre photothèque à la place de celles des médias.
// Usage : node scripts/social/generate_annonce_design.js <adresse du site local> <dossier de sortie>
const { chromium } = require('playwright');
const [, , SITE, SORTIE] = process.argv;
const PHOTOS = [['assets/banque/cuba-4.jpg', 'Marina Endzhirgli / Pexels'], ['assets/banque/ukraine-7.jpg', 'Max Kladitin / Pexels']];

// [nom, page, téléphone ou ordinateur, ce qu'il faut faire avant la photo] : version claire seulement, aucun écran montré deux fois (demande du propriétaire)
const VUES = [
  ['accueil', '/', false],
  ['actualite', '/actualite.html', true, async p => { await p.locator('main article, main li, main details').filter({ hasText: 'Après avoir frappé Cuba' }).first().click({ position: { x: 150, y: 330 } }); await p.waitForTimeout(400); await p.evaluate(() => scrollTo({ top: 124, behavior: 'instant' })); }],
  ['scenario', '/archives/2026-12-30.html', true],
  ['suites', '/archives/2026-12-30.html', true, async p => { await p.evaluate(() => scrollTo({ top: document.querySelector('#scenarios').getBoundingClientRect().top + scrollY - 18, behavior: 'instant' })); }],
  ['rembobine', '/actualite.html?rembobine=1', true],
  ['quiz', '/quiz.html', true, async p => { await p.locator('[data-n]').first().click(); }],
];

const IMG = n => 'data:image/png;base64,' + require('fs').readFileSync(`${SORTIE}/${n}.png`).toString('base64');
const tel = (n, css) => `<div class="tel" style="${css}"><img src="${IMG(n)}"></div>`;
// Dernière carte, sobre comme une carte de vœux : l'éventail du site devient un sapin en traits fins (un seul départ, l'étoile, et beaucoup de suites) ;
// dans le ciel, le traîneau du Père Noël en silhouette.
const ENCRE = '#1f3a2d', OR = '#b8781a';
const etoile = (x, y, r, o = 1) => `<path fill="${OR}" opacity="${o}" d="M${x} ${y - r}Q${x} ${y} ${x + r * .72} ${y}Q${x} ${y} ${x} ${y + r}Q${x} ${y} ${x - r * .72} ${y}Q${x} ${y} ${x} ${y - r}Z"/>`;
const renne = (x, y) => `<g transform="translate(${x} ${y})" stroke="${ENCRE}" stroke-linecap="round" stroke-linejoin="round" fill="none">
<path d="M-24 0C-10 -5 8 -4 22 -3" stroke-width="19"/><path d="M22 -5L37 -27" stroke-width="11"/><path d="M37 -30L52 -24" stroke-width="10"/>
<path d="M36 -34L32 -42" stroke-width="5"/><path d="M39 -36C34 -50 38 -58 30 -68M37 -50L48 -60M35 -56L24 -58" stroke-width="3.2"/>
<path d="M22 4L42 10L54 2M16 6L32 20L46 18" stroke-width="5"/><path d="M-28 4L-42 16L-58 16M-22 6L-32 24L-48 30" stroke-width="5"/><path d="M-33 -4L-40 -10" stroke-width="5"/></g>`;
const TRAINEAU = `<g stroke="${ENCRE}" stroke-linecap="round" stroke-linejoin="round">
<path d="M-62 -34C-64 -6 -52 8 -30 8H30C46 8 52 -4 50 -22C40 -12 26 -14 14 -16H-30C-46 -18 -48 -34 -62 -34z" fill="${ENCRE}" stroke-width="3"/>
<path d="M-60 28H48C64 28 70 16 64 6M-32 10V28M24 10V28" fill="none" stroke-width="4.5"/>
<path d="M-50 -22C-60 -52 -38 -66 -26 -58C-14 -50 -14 -32 -18 -18z" fill="${ENCRE}" stroke-width="2"/>
<path d="M-12 -14C-12 -42 0 -48 8 -48C20 -46 24 -30 24 -14z" fill="${ENCRE}" stroke-width="2"/><circle cx="8" cy="-57" r="10" fill="${ENCRE}" stroke="none"/>
<path d="M-3 -62C-2 -76 10 -78 18 -64M2 -72C-8 -76 -14 -72 -17 -64" fill="${ENCRE}" stroke-width="4"/><circle cx="-18" cy="-61" r="4.5" fill="${ENCRE}" stroke="none"/>
<path d="M14 -36L36 -30" stroke-width="7" fill="none"/></g>`;
const fetes = () => {
  const n = 45, traits = Array.from({ length: n }, (_, k) => {
    const t = (k / (n - 1)) * 2 - 1, or = k % 11 === 5;
    return `<path d="M700 640C${700 + t * 30} 850 ${700 + t * 170} 1060 ${700 + t * 300} ${1262 + 26 * (1 - t * t)}" stroke="${or ? OR : '#2f6b4b'}" stroke-width="${or ? 3.2 : 2}"/>`;
  });
  const ciel = [[640, 560, 13], [985, 610, 20], [905, 720, 11], [80, 900, 12], [250, 985, 18], [470, 880, 12], [130, 1120, 10], [1010, 860, 13], [400, 1120, 11], [330, 610, 12], [860, 545, 11]].map(([x, y, r]) => etoile(x, y, r, .9));
  return `<svg width="1080" height="1350" viewBox="0 0 1080 1350" fill="none">${ciel.join('')}${traits.join('')}
<path d="M700 1290V1312" stroke="${ENCRE}" stroke-width="22"/><path d="M72 1312H1008" stroke="#121212" stroke-width="3"/>${etoile(700, 622, 62)}
<path d="M72 860C150 830 190 806 226 776" stroke="${OR}" stroke-width="2.4" stroke-dasharray="1 11" stroke-linecap="round"/>
<g transform="translate(190 742) rotate(-14) scale(.92)">${TRAINEAU}<path d="M36 -30L342 -8M50 -8L342 2" stroke="${ENCRE}" stroke-width="2"/>${renne(160, -4)}${renne(290, -4)}</g></svg>`;
};
const CARTES = () => [
  ['Nouveau', 'Scénario fait peau neuve', 'Un site qui se lit comme un journal, sur téléphone comme sur ordinateur.', `<div class="ord"><i></i><i></i><i></i><img src="${IMG('accueil')}"></div>`],
  ['L’actualité', 'Les nouvelles importantes passent en premier', 'Touchez un titre\u00a0: un résumé simple s’ouvre, avec le lien vers l’article.', tel('actualite', 'left:250px;width:580px')],
  ['Le scénario du jour', 'Chaque jour, une question et notre réponse', 'Le contexte, les chiffres, puis trois suites possibles et leurs chances.', tel('scenario', 'left:72px;width:452px') + tel('suites', 'left:556px;width:452px;top:70px')],
  ['On rembobine et le quiz', 'Sept jours d’actualité à feuilleter', 'Puis dix questions pour voir ce que vous en avez retenu.', tel('rembobine', 'left:72px;width:452px') + tel('quiz', 'left:556px;width:452px;top:70px')],
  ['', 'Bonnes fêtes à tous\u00a0!', '<strong>Rien n’est écrit à\u00a0l’avance…</strong>La suite, c’est à vous de l’écrire.', fetes()],
];
const PAGE = ([label, titre, texte, visuel], i, toutes) => `<!doctype html><html lang="fr"><head><base href="${SITE}/"><link rel="stylesheet" href="assets/journal.css"><style>
html,body{width:1080px;height:1350px;overflow:hidden;background:#f4efe4;color:#121212;font-family:Archivo}
.haut{position:absolute;z-index:1;left:72px;right:72px;top:56px;display:flex;align-items:center;gap:14px;padding-bottom:24px;border-bottom:5px solid #121212}
.haut img{width:46px;height:46px}.haut b{font:700 44px/1 Fraunces}.haut b span{color:#99600b}.haut em{margin-left:auto;font:600 26px Archivo;font-style:normal;color:#595959}
.texte{position:absolute;z-index:1;left:72px;right:72px;top:172px}
.label{font:700 30px/1.2 Archivo;color:#99600b}h1{font:800 82px/1.02 Archivo;font-stretch:80%;letter-spacing:-.01em;margin:10px 0 18px;text-wrap:balance}${label ? '' : 'h1{font-size:72px;white-space:nowrap;margin:0 0 20px}.texte p{font-size:46px;font-weight:600;color:#121212}strong{display:block;font:800 83px/1.02 Archivo;font-stretch:80%;color:#99600b;margin-bottom:22px;white-space:nowrap}'}${i ? '' : 'h1{font-size:124px;line-height:.98}p{font-size:36px}'}
p{font:450 34px/1.32 Archivo;color:#3a3a3a;text-wrap:balance}
.visuel{position:absolute;left:0;right:0;top:${!i ? 600 : label ? 540 : 0}px;bottom:0;overflow:hidden}
.tel{position:absolute;top:0;background:#fff;border:9px solid #121212;border-radius:52px;overflow:hidden;box-shadow:0 26px 60px rgba(60,40,10,.2)}.tel img,.ord img{display:block;width:100%}
.visuel{padding-top:0}.ord{position:absolute;left:72px;width:936px;top:0;background:#fff;border-radius:18px;overflow:hidden;box-shadow:0 26px 60px rgba(60,40,10,.2);padding-top:38px}
.ord i{position:absolute;top:13px;left:20px;width:12px;height:12px;border-radius:50%;background:#d9d2c3}.ord i+i{left:40px}.ord i+i+i{left:60px}
.suite{position:absolute;right:16px;bottom:44px;width:76px;height:76px;border-radius:50%;background:#b8781a;display:grid;place-items:center;box-shadow:0 8px 22px rgba(60,40,10,.28)}
</style></head><body><div class="haut"><img src="assets/logo.svg"><b>Scéna<span>rio</span></b><em>lesscenarios.fr</em></div>
<div class="texte">${label ? `<div class="label">${label}</div>` : ''}<h1>${titre}</h1><p>${texte}</p></div><div class="visuel">${visuel}</div>
${i < toutes.length - 1 ? '<div class="suite"><svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg></div>' : ''}</body></html>`;

(async () => {
  const nav = await chromium.launch();
  await Promise.all(VUES.map(async ([nom, page, tel, avant]) => {
    const p = await nav.newPage({ viewport: tel ? { width: 390, height: 844 } : { width: 1180, height: 800 }, deviceScaleFactor: tel ? 3 : 2, colorScheme: 'light', isMobile: tel, hasTouch: tel });
    await p.goto(SITE + page, { waitUntil: 'load', timeout: 30000 }).catch(() => {});
    await p.evaluate(photos => {
      let n = 0;
      for (const img of document.images) {
        if (!img.src.startsWith('http') || img.src.startsWith(location.origin)) continue;
        const [fichier, credit] = photos[n++ % photos.length];
        img.removeAttribute('srcset'); img.src = '/' + fichier; img.loading = 'eager';
        const c = img.closest('figure')?.querySelector('figcaption'); if (c) c.textContent = 'Photo\u00a0: ' + credit;
      }
    }, PHOTOS);
    await p.waitForTimeout(800);
    if (avant) await avant(p).catch(e => console.log(nom, String(e).slice(0, 200)));
    await p.waitForTimeout(900);
    await p.screenshot({ path: `${SORTIE}/${nom}.png` });
    await p.close();
  }));
  const p = await nav.newPage({ viewport: { width: 1080, height: 1350 }, colorScheme: 'light' });
  await p.goto(SITE + '/robots.txt');
  for (const [i, carte] of CARTES().entries()) {
    await p.setContent(PAGE(carte, i, CARTES()), { waitUntil: 'load' });
    await p.evaluate(() => document.fonts.ready);
    console.log(i + 1, await p.evaluate(() => Math.round(document.querySelector('.texte').getBoundingClientRect().bottom)));
    await p.screenshot({ path: `${SORTIE}/carte${i ? '-' + (i + 1) : ''}.jpg`, type: 'jpeg', quality: 92 });
  }
  await nav.close();
})();
