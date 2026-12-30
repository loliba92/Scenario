// Captures du site et cartes (1080 x 1350) pour l'annonce du nouveau design (30 décembre 2026) : de vraies pages, avec les photos de notre photothèque à la place de celles des médias.
// Usage : node scripts/social/generate_annonce_design.js <adresse du site local> <dossier de sortie> [video]
const { chromium } = require('playwright');
const [, , SITE, SORTIE, VIDEO] = process.argv;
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
// Pour la vidéo (generate_video_fetes.py) : des écrans plus longs, qu'elle fait défiler, et l'état d'avant (« photo ») puis d'après le geste.
const ouvrir = p => p.locator('main article, main li, main details').filter({ hasText: 'Après avoir frappé Cuba' }).first().click({ position: { x: 150, y: 330 } });
const GESTES = {}, noter = async (n, l) => { const b = await l.boundingBox(); GESTES[n] = { x: b.x + b.width / 2, y: b.y + b.height / 2 }; };
const VUES_VIDEO = [
  ['accueil', '/', false],
  ['v-accueil', '/', true, null, 1900],
  ['v-actu-2', '/actualite.html', true, async (p, photo) => { await photo('v-actu-1'); const a = p.locator('main article, main li, main details').filter({ hasText: 'Après avoir frappé Cuba' }).first(), avant = await a.boundingBox(); await ouvrir(p); await p.waitForTimeout(700); const apres = await a.boundingBox(); GESTES.actu = { bas: avant.y + avant.height, plus: apres.height - avant.height, x: 150, y: avant.y + 330 }; }, 1500],
  ['v-scenario', '/archives/2026-12-30.html', true, null, 1700],
  ['v-suites', '/archives/2026-12-30.html', true, async p => { await p.evaluate(() => scrollTo({ top: document.querySelector('#scenarios').getBoundingClientRect().top + scrollY - 18, behavior: 'instant' })); }, 1500],
  ['v-rembobine-2', '/actualite.html?rembobine=1', true, async (p, photo) => { await photo('v-rembobine-1'); await p.getByText('Suivante', { exact: true }).click(); await p.waitForTimeout(500); }],
  ['v-quiz-2', '/quiz.html', true, async (p, photo) => {          // la bonne réponse : on essaie les choix l'un après l'autre
    for (let i = 0; i < 4; i++) {
      await p.locator('[data-n]').first().click(); await p.waitForTimeout(200); await photo('v-quiz-1');
      await p.locator('.qz-c').nth(i).click(); await p.waitForTimeout(300);
      if (await p.locator('.qz-c').nth(i).evaluate(b => /bon|juste|ok/.test(b.className))) return noter('quiz', p.locator('.qz-c').nth(i));
      await p.reload(); await p.waitForTimeout(500);
    } }],
];

const IMG = n => 'data:image/png;base64,' + require('fs').readFileSync(`${SORTIE}/${n}.png`).toString('base64');
const tel = (n, css) => `<div class="tel" style="${css}"><img src="${IMG(n)}"></div>`;
const CARTES = () => [
  ['Nouveau', 'Scénario fait peau neuve', 'Un site qui se lit comme un journal, sur téléphone comme sur ordinateur.', `<div class="ord"><i></i><i></i><i></i><img src="${IMG('accueil')}"></div>`],
  ['L’actualité', 'Les nouvelles importantes passent en premier', 'Touchez un titre\u00a0: un résumé simple s’ouvre, avec le lien vers l’article.', tel('actualite', 'left:250px;width:580px')],
  ['Le scénario du jour', 'Chaque jour, une question et notre réponse', 'Le contexte, les chiffres, puis trois suites possibles et leurs chances.', tel('scenario', 'left:72px;width:452px') + tel('suites', 'left:556px;width:452px;top:70px')],
  ['On rembobine et le quiz', 'Sept jours d’actualité à feuilleter', 'Puis dix questions pour voir ce que vous en avez retenu.', tel('rembobine', 'left:72px;width:452px') + tel('quiz', 'left:556px;width:452px;top:70px')],
];
const PAGE = ([label, titre, texte, visuel], i) => `<!doctype html><html lang="fr"><head><base href="${SITE}/"><link rel="stylesheet" href="assets/journal.css"><style>
html,body{width:1080px;height:1350px;overflow:hidden;background:#fff;color:#121212;font-family:Archivo}
.fil{position:absolute;z-index:2;left:0;right:0;top:0;height:10px;background:#121212}.fil i{position:absolute;left:0;top:0;height:10px;width:${(i + 1) * 20}%;background:#b8781a}
.pied{position:absolute;z-index:2;left:0;right:0;bottom:0;height:140px;padding:0 64px;background:#fff;border-top:2px solid #d8d8d8;display:flex;align-items:center;gap:28px;font:600 32px Archivo;color:#595959}
.pied strong{margin-left:auto;font:700 80px/1 Fraunces;color:#121212;padding-bottom:8px}.pied strong span{color:#99600b}
.texte{position:absolute;z-index:1;left:72px;right:72px;top:62px}
.label{font:700 30px/1.2 Archivo;color:#99600b}h1{font:800 82px/1.02 Archivo;font-stretch:80%;letter-spacing:-.01em;margin:10px 0 18px;text-wrap:balance}${i ? '' : 'h1{font-size:124px;line-height:.98}p{font-size:36px}'}
p{font:450 34px/1.32 Archivo;color:#3a3a3a;text-wrap:balance}
.visuel{position:absolute;left:0;right:0;top:${i ? 430 : 490}px;bottom:140px;overflow:hidden}
.tel{position:absolute;top:0;background:#fff;border:9px solid #121212;border-radius:52px;overflow:hidden;box-shadow:0 26px 60px rgba(0,0,0,.2)}.tel img,.ord img{display:block;width:100%}
.visuel{padding-top:0}.ord{position:absolute;left:72px;width:936px;top:0;background:#fff;border-radius:18px;overflow:hidden;box-shadow:0 26px 60px rgba(0,0,0,.2);padding-top:38px}
.ord i{position:absolute;top:13px;left:20px;width:12px;height:12px;border-radius:50%;background:#d0d0d0}.ord i+i{left:40px}.ord i+i+i{left:60px}
.suite{width:72px;height:72px;border-radius:50%;background:#b8781a;display:grid;place-items:center}
</style></head><body><div class="fil"><i></i></div>
<div class="texte"><div class="label">${label}</div><h1>${titre}</h1><p>${texte}</p></div><div class="visuel">${visuel}</div>
${'<div class="pied"><span>Mercredi 30 décembre</span><strong>Scéna<span>rio</span></strong><div class="suite"><svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M13 6l6 6-6 6"/></svg></div></div>'}</body></html>`;

(async () => {
  const nav = await chromium.launch();
  await Promise.all((VIDEO ? VUES_VIDEO : VUES).map(async ([nom, page, tel, avant, haut]) => {
    const p = await nav.newPage({ viewport: tel ? { width: 390, height: haut || 844 } : { width: 1180, height: 800 }, deviceScaleFactor: tel ? 3 : 2, colorScheme: 'light', isMobile: tel, hasTouch: tel });
    await p.goto(SITE + page, { waitUntil: 'load', timeout: 30000 }).catch(() => {});
    const remplacer = () => p.evaluate(photos => {
      let n = 0;
      document.querySelectorAll('figcaption').forEach(c => c.remove());      // ni crédit ni source sur nos images (demande du propriétaire) : ils sont dans le texte de la publication
      for (const img of document.images) {
        if (!img.src.startsWith('http') || img.src.startsWith(location.origin)) continue;
        const [fichier] = photos[n++ % photos.length];
        img.removeAttribute('srcset'); img.src = '/' + fichier; img.loading = 'eager';
      }
    }, PHOTOS);
    await remplacer();
    await p.waitForTimeout(800);
    const photo = n => p.screenshot({ path: `${SORTIE}/${n}.png` });
    await p.addInitScript(() => { let g = 11; Math.random = () => (g = g * 16807 % 2147483647) / 2147483647; });
    if (nom === 'v-quiz-2') await p.reload();
    if (avant) await avant(p, photo).catch(e => console.log(nom, String(e).slice(0, 200)));
    if (VIDEO) await remplacer();
    await p.waitForTimeout(900);
    await p.screenshot({ path: `${SORTIE}/${nom}.png` });
    await p.close();
  }));
  if (VIDEO) { require('fs').writeFileSync(`${SORTIE}/gestes.json`, JSON.stringify(GESTES)); return nav.close(); }
  const p = await nav.newPage({ viewport: { width: 1080, height: 1350 }, colorScheme: 'light' });
  await p.goto(SITE + '/robots.txt');
  for (const [i, carte] of CARTES().entries()) {
    await p.setContent(PAGE(carte, i), { waitUntil: 'load' });
    await p.evaluate(() => document.fonts.ready);
    console.log(i + 1, await p.evaluate(() => Math.round(document.querySelector('.texte').getBoundingClientRect().bottom)));
    await p.screenshot({ path: `${SORTIE}/carte${i ? '-' + (i + 1) : ''}.jpg`, type: 'jpeg', quality: 92 });
  }
  // la dernière carte, sans flèche : la carte de vœux, dessinée en double taille puis réduite
  await p.goto(SITE + '/assets/social/annonce/carte-de-fetes.html', { waitUntil: 'load' });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(500);
  await p.screenshot({ path: `${SORTIE}/carte-5.jpg`, type: 'jpeg', quality: 93 });
  await nav.close();
})();
