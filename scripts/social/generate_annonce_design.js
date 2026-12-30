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
// Dernière carte : l'éventail du site devient un sapin (un seul départ, l'étoile, et beaucoup de suites), avec le Père Noël, des cadeaux et de la neige
const etoile = (x, y, r, couleur = '#b8781a', o = 1) => `<path fill="${couleur}" opacity="${o}" d="M${Array.from({ length: 10 }, (_, k) => {
  const a = Math.PI * (k / 5 - .5), d = k % 2 ? r * .42 : r; return `${(x + d * Math.cos(a)).toFixed(1)} ${(y + d * Math.sin(a)).toFixed(1)}`; }).join('L')}Z" stroke="${couleur}" stroke-width="${r / 7}" stroke-linejoin="round"/>`;
const branche = (t, u) => {          // un point du sapin : t de -1 (gauche) à 1 (droite), u de 0 (étoile) à 1 (pied)
  const b = (a, c, d, e) => (1 - u) ** 3 * a + 3 * (1 - u) ** 2 * u * c + 3 * (1 - u) * u * u * d + u ** 3 * e;
  return [365 + b(0, t * 40, t * 170, t * 285), b(612, 800, 1000, 1190)];
};
const cadeau = (x, y, l, h, fond, ruban) => `<rect x="${x}" y="${y - h}" width="${l}" height="${h}" rx="6" fill="${fond}"/><rect x="${x + l / 2 - 7}" y="${y - h}" width="14" height="${h}" fill="${ruban}"/>
<path d="M${x + l / 2} ${y - h}c-40 -38 -52 6 0 0c52 6 40 -38 0 0" fill="none" stroke="${ruban}" stroke-width="8" stroke-linejoin="round"/>`;
const PERE_NOEL = `<g transform="translate(815 0)">
<path d="M-62 1150h50v52h-66q-6 -26 16 -30zM62 1150h-50v52h66q6 -26 -16 -30z" fill="#1d1a17"/>
<path d="M-78 960C-150 1000 -158 1060 -142 1086L-100 1076C-104 1040 -88 1020 -60 1010zM78 960C150 1000 158 1060 142 1086L100 1076C104 1040 88 1020 60 1010z" fill="#a8402d"/>
<circle cx="-122" cy="1096" r="25" fill="#3f8a62"/><circle cx="122" cy="1096" r="25" fill="#3f8a62"/>
<path d="M-70 940Q0 910 70 940Q118 1050 112 1162Q0 1190 -112 1162Q-118 1050 -70 940z" fill="#b5503a"/>
<path d="M-115 1138Q0 1168 115 1138L115 1168Q0 1198 -115 1168z" fill="#e6dcc6"/>
<path d="M-108 1062Q0 1088 108 1062L111 1094Q0 1120 -111 1094z" fill="#1d1a17"/><rect x="-24" y="1068" width="48" height="42" rx="6" fill="none" stroke="#dfa84a" stroke-width="9"/>
<circle cx="0" cy="880" r="66" fill="#f0c9a6"/>
<path d="M-70 872C-92 960 -50 1022 0 1030C50 1022 92 960 70 872C52 902 30 906 0 902C-30 906 -52 902 -70 872z" fill="#fff"/>
<path d="M0 906C-16 888 -44 892 -54 912C-34 926 -12 922 0 910C12 922 34 926 54 912C44 892 16 888 0 906z" fill="#efe9dc"/>
<path d="M-13 932Q0 944 13 932" stroke="#a8402d" stroke-width="5" stroke-linecap="round" fill="none"/>
<circle cx="0" cy="890" r="12" fill="#dc9474"/><circle cx="-24" cy="868" r="6" fill="#1d1a17"/><circle cx="24" cy="868" r="6" fill="#1d1a17"/>
<path d="M-70 836C-62 750 0 716 62 742C104 760 118 800 116 838C100 812 84 800 66 800L70 836z" fill="#b5503a"/><circle cx="116" cy="848" r="20" fill="#fff"/>
<rect x="-84" y="820" width="168" height="36" rx="18" fill="#fff"/></g>`;
const fetes = () => {
  const n = 31, traits = Array.from({ length: n }, (_, k) => {
    const t = (k / (n - 1)) * 2 - 1;
    return `<path d="M365 612C${365 + t * 40} 800 ${365 + t * 170} 1000 ${365 + t * 285} 1190" stroke="${k % 5 === 2 ? '#b8781a' : '#3f8a62'}" stroke-width="3.4"/>`;
  });
  const boules = [[-.5, .42], [.45, .5], [-.1, .6], [-.72, .68], [.7, .74], [.18, .8], [-.4, .86], [-.88, .93], [.52, .93], [.92, .95]].map(([t, u], k) => {
    const [x, y] = branche(t, u); return `<circle cx="${x}" cy="${y}" r="${12 + u * 7}" fill="${['#b5503a', '#dfa84a', '#4d7396'][k % 3]}" stroke="#f4efe4" stroke-width="4"/>`; });
  const ciel = [[640, 610, 15], [930, 560, 22], [1010, 690, 12], [120, 640, 17], [90, 850, 12], [560, 760, 12], [700, 720, 18], [860, 235, 26], [965, 330, 15], [790, 370, 12], [985, 215, 11], [205, 760, 10]].map(([x, y, r]) => etoile(x, y, r, '#dfa84a'));
  const neige = [[60, 720], [180, 930], [250, 620], [490, 650], [600, 860], [640, 990], [760, 640], [860, 660], [1020, 800], [1030, 980], [50, 1010], [570, 560], [820, 560]].map(([x, y], k) => `<circle cx="${x}" cy="${y}" r="${5 + k % 3 * 2}" fill="#fff"/>`);
  return `<svg width="1080" height="1350" viewBox="0 0 1080 1350" fill="none">${neige.join('')}${ciel.join('')}<path d="M0 1200C220 1150 420 1168 620 1180S940 1160 1080 1176V1350H0z" fill="#fff"/>
<rect x="341" y="1180" width="48" height="56" rx="4" fill="#7a5326"/><path d="M365 612C325 800 195 1000 80 1190Q365 1236 650 1190C535 1000 405 800 365 612z" fill="#3f8a62" opacity=".16"/>${traits.join('')}<path d="M80 1190Q365 1236 650 1190" stroke="#3f8a62" stroke-width="4"/>
${boules.join('')}${etoile(365, 606, 44, '#b8781a')}${cadeau(120, 1268, 120, 86, '#b5503a', '#f0d9a8')}${cadeau(258, 1280, 84, 62, '#4d7396', '#fff')}${cadeau(470, 1272, 104, 78, '#dfa84a', '#b5503a')}
<g transform="translate(0 58)">${PERE_NOEL}</g></svg>`;
};
const CARTES = () => [
  ['Nouveau', 'Scénario fait peau neuve', 'Un site qui se lit comme un journal, sur téléphone comme sur ordinateur.', `<div class="ord"><i></i><i></i><i></i><img src="${IMG('accueil')}"></div>`],
  ['L’actualité', 'Les nouvelles importantes passent en premier', 'Touchez un titre\u00a0: un résumé simple s’ouvre, avec le lien vers l’article.', tel('actualite', 'left:250px;width:580px')],
  ['Le scénario du jour', 'Chaque jour, une question et notre réponse', 'Le contexte, les chiffres, puis trois suites possibles et leurs chances.', tel('scenario', 'left:72px;width:452px') + tel('suites', 'left:556px;width:452px;top:70px')],
  ['On rembobine et le quiz', 'Sept jours d’actualité à feuilleter', 'Puis dix questions pour voir ce que vous en avez retenu.', tel('rembobine', 'left:72px;width:452px') + tel('quiz', 'left:556px;width:452px;top:70px')],
  ['', 'Bonnes fêtes<br>à tous\u00a0!', 'Rien n’est écrit à l’avance… La suite, c’est à vous de l’écrire.', fetes()],
];
const PAGE = ([label, titre, texte, visuel], i, toutes) => `<!doctype html><html lang="fr"><head><base href="${SITE}/"><link rel="stylesheet" href="assets/journal.css"><style>
html,body{width:1080px;height:1350px;overflow:hidden;background:#f4efe4;color:#121212;font-family:Archivo}
.haut{position:absolute;z-index:1;left:72px;right:72px;top:56px;display:flex;align-items:center;gap:14px;padding-bottom:24px;border-bottom:5px solid #121212}
.haut img{width:46px;height:46px}.haut b{font:700 44px/1 Fraunces}.haut b span{color:#99600b}.haut em{margin-left:auto;font:600 26px Archivo;font-style:normal;color:#595959}
.texte{position:absolute;z-index:1;left:72px;right:72px;top:172px}
.label{font:700 30px/1.2 Archivo;color:#99600b}h1{font:800 82px/1.02 Archivo;font-stretch:80%;letter-spacing:-.01em;margin:10px 0 18px;text-wrap:balance}${i && label ? '' : 'h1{font-size:124px;line-height:.98}p{font-size:36px}'}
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
