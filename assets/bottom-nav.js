/*
 * Barre de navigation du bas — mobile uniquement (≤ 720 px).
 *
 * Partagée par toutes les pages (comme pwa-install.js) : le script injecte
 * lui-même son CSS et son HTML, donc il n'y a rien d'autre à recopier dans
 * les gabarits que la balise <script>. Les liens sont calculés à partir de
 * l'adresse de ce fichier, ce qui fonctionne aussi bien depuis la racine
 * que depuis archives/, hebdo/ ou en/.
 *
 * 4 onglets directs en français (Accueil, Actualité, Scénarios, Météo) + « Plus » (5 éléments ; 4 onglets + « Plus » en anglais)
 * qui ouvre un petit panneau (Météo, Décryptages, quiz, Glossaire, Le projet, Newsletter, Spotify, Soutenir).
 * Sur mobile, le menu du haut est masqué pour éviter un double menu ;
 * sur ordinateur, en français, le menu du haut reprend les mêmes entrées.
 */
/*
 * Bouton « Retour » (9 décembre 2026) : dans l'application installée, il n'y a ni barre d'adresse ni bouton retour du
 * navigateur. On ajoute donc une fine barre « ‹ Retour » en haut de chaque page, sauf sur l'accueil.
 * Ajouté par ce script partagé, donc présent aussi sur les éditions passées sans modifier leurs fichiers.
 * Il revient à la page précédente si elle appartient au site ; sinon (notification, lien partagé), à la page parente.
 */
(function () {
  "use strict";
  var installee = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
  if (!installee) return;
  if (/^\/(en\/)?(index\.html)?$/.test(location.pathname)) return;      // accueil : rien où revenir
  var tete = document.querySelector("header.masthead");
  if (!tete || tete.querySelector(".retour-barre")) return;
  var el = document.currentScript;
  var src = el ? el.getAttribute("src") || "" : "";
  var racine = src.replace(/assets\/bottom-nav\.js.*$/, "");
  var en = (document.documentElement.lang || "fr").slice(0, 2) === "en";
  var parent = en ? racine + "en/" : (/\/archives\/[^/]+\.html$/.test(location.pathname) ? racine + "archives.html" : racine + "index.html");
  var css = document.createElement("style");
  css.textContent =
    ".retour-barre{padding-top:env(safe-area-inset-top,0px)}" +
    ".retour-btn{display:inline-flex;align-items:center;gap:6px;min-height:44px;min-width:44px;padding:0 14px 0 4px;margin-left:-4px;" +
    "background:none;border:0;color:var(--gold,#cf9d4c);font:600 .95rem/1 Inter,system-ui,sans-serif;cursor:pointer;text-decoration:none}" +
    ".retour-btn svg{width:22px;height:22px;flex:none}" +
    ".retour-btn:focus-visible{outline:2px solid var(--gold,#cf9d4c);outline-offset:2px;border-radius:6px}";
  document.head.appendChild(css);
  var barre = document.createElement("div");
  barre.className = "retour-barre";
  barre.innerHTML = '<div class="wrap"><a class="retour-btn" href="' + parent + '"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>' + (en ? "Back" : "Retour") + "</a></div>";
  barre.querySelector("a").addEventListener("click", function (e) {
    var vientDuSite = document.referrer && document.referrer.indexOf(location.origin) === 0;
    if (vientDuSite && history.length > 1) { e.preventDefault(); history.back(); }
  });
  tete.insertBefore(barre, tete.firstChild);
})();

(function () {
  "use strict";

  if (document.getElementById("bottom-nav")) return;

  var script = document.currentScript;
  if (!script) {
    var all = document.getElementsByTagName("script");
    for (var i = 0; i < all.length; i++) {
      if ((all[i].getAttribute("src") || "").indexOf("bottom-nav.js") !== -1) script = all[i];
    }
  }
  // Application installée sur Android récent : la page s'étend sous la barre système. Sans « viewport-fit=cover »,
  // la marge de sécurité du bas reste à zéro et la barre est dessinée à moitié sous la barre système (libellés coupés).
  var vp = document.querySelector('meta[name="viewport"]');
  if (vp && !/viewport-fit/.test(vp.getAttribute("content") || "")) {
    vp.setAttribute("content", vp.getAttribute("content") + ", viewport-fit=cover");
  }

  // Filet de sécurité : si le téléphone ne signale aucune marge en bas alors que l'application est installée
  // (fenêtre étendue sous la barre système), on en réserve une nous-mêmes (retour du 20 octobre 2026, libellés coupés).
  var sonde = document.createElement("div");
  sonde.style.cssText = "position:fixed;left:0;bottom:0;visibility:hidden;pointer-events:none;padding-bottom:env(safe-area-inset-bottom,0px)";
  document.documentElement.appendChild(sonde);
  var marge = parseFloat(getComputedStyle(sonde).paddingBottom) || 0;
  document.documentElement.removeChild(sonde);
  var installee = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || window.navigator.standalone === true;
  document.documentElement.style.setProperty("--bn-safe", marge > 0 ? marge + "px" : installee ? "20px" : "0px");

  var src = script ? script.getAttribute("src") || "" : "";
  var root = src.replace(/assets\/bottom-nav\.js.*$/, "");

  var SIGNAUX = false;   // signaux en pause (25 décembre 2026) : la météo prend leur place dans la barre
  var LANG = (document.documentElement.lang || "fr").slice(0, 2) === "en" ? "en" : "fr";
  var T = LANG === "en"
    ? { nav: "Main navigation", home: "Home", archives: "Archives", search: "Search", glossary: "Glossary", project: "The project",
        more: "More", press: "Press review", newsletter: "Newsletter", contact: "Contact", follow: "Follow us", support: "Support us",
        spotify: "Listen on Spotify", private: "Private access", close: "Close" }
    : { nav: "Navigation principale", home: "Accueil", archives: "Scénarios", search: "Recherche", glossary: "Glossaire", project: "Le projet",
        more: "Plus", newsletter: "Newsletter", contact: "Contact", follow: "Nous suivre", support: "Soutenir",
        spotify: "Écouter sur Spotify", private: "Accès privé", close: "Fermer", themes: "Matières", upcoming: "Signaux", news: "Actualité", climate: "Météo", decryptages: "Décryptages", culture: "Monde &amp; Culture" };

  function svg(paths) {
    return '<svg aria-hidden="true" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" ' +
           'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + paths + "</svg>";
  }

  // Mêmes pictogrammes que le menu du haut, pour rester cohérent.
  var ICONS = {
    // Logo du site en couleur (assets/logo.svg, recadré) à la place de la maison.
    home: '<svg aria-hidden="true" viewBox="28 26 64 74" width="26" height="26" fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round">' +
          '<path d="M57,96 L57,70 Q57,65 60,63 M63,96 L63,70 Q63,65 60,63 M60,63 L60,55 M60,63 L53.4,56.9 M60,63 L66.6,56.9" stroke="#cf9d4c"/>' +
          '<path d="M60,55 L60,31 M55.8,38.9 L60,31 L64.2,38.9" stroke="#6f8fae"/>' +
          '<path d="M53.4,56.9 L34,39 M36.97,47.5 L34,39 L42.69,41.3" stroke="#5e9c78"/>' +
          '<path d="M66.6,56.9 L86,39 M83.03,47.5 L86,39 L77.31,41.3" stroke="#bd6248"/></svg>',
    archives: svg('<rect x="4" y="4.5" width="16" height="4" rx="1"/><path d="M5 8.5v9.5a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8.5"/><line x1="10" y1="13" x2="14" y2="13"/>'),
    news: svg('<rect x="4" y="4.5" width="16" height="15" rx="2"/><line x1="8" y1="9" x2="16" y2="9"/><line x1="8" y1="12.5" x2="16" y2="12.5"/><line x1="8" y1="16" x2="13" y2="16"/>'),
    search: svg('<circle cx="11" cy="11" r="6.5"/><line x1="16" y1="16" x2="20.5" y2="20.5"/>'),
    glossary: svg('<path d="M12 6.5c-1.6-1.2-3.7-1.7-6-1.7v13c2.3 0 4.4.5 6 1.7 1.6-1.2 3.7-1.7 6-1.7v-13c-2.3 0-4.4.5-6 1.7Z"/><line x1="12" y1="6.5" x2="12" y2="19.5"/>'),
    project: svg('<path d="m12 3 8 4.5-8 4.5-8-4.5Z"/><path d="m4 12 8 4.5 8-4.5"/><path d="m4 16.5 8 4.5 8-4.5"/>'),
    more: svg('<circle cx="5.5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18.5" cy="12" r="1.3"/>'),
    press: svg('<rect x="3.5" y="5.5" width="13" height="14" rx="1.5"/><path d="M16.5 8.5h2.5a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-13"/><line x1="7" y1="9.5" x2="13" y2="9.5"/><line x1="7" y1="13" x2="13" y2="13"/><line x1="7" y1="16.5" x2="11" y2="16.5"/>'),
    newsletter: svg('<rect x="3.5" y="5.5" width="17" height="13" rx="1.5"/><path d="M4.5 7 12 12.5 19.5 7"/>'),
    contact: svg('<path d="M4 6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v8a1.5 1.5 0 0 1-1.5 1.5H10l-4 3.5V16H5.5A1.5 1.5 0 0 1 4 14.5Z"/>'),
    follow: svg('<path d="M6 10.5a6 6 0 0 1 12 0c0 3.2 1 4.7 1.5 5.3H4.5C5 15.2 6 13.7 6 10.5Z"/><path d="M10.3 18.5a1.8 1.8 0 0 0 3.4 0"/>'),
    themes: svg('<path d="M4 4h7l9 9-7 7-9-9Z"/><circle cx="8.5" cy="8.5" r="1.2"/>'),
    upcoming: svg('<rect x="4" y="5.5" width="16" height="14" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>'),
    support: svg('<path d="M5 9h11v6a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4Z"/><path d="M16 10.5h1.5a2 2 0 0 1 0 4H16"/><path d="M8.5 4.5c-.6.7-.6 1.3 0 2M12 4.5c-.6.7-.6 1.3 0 2"/>'),
    spotify: svg('<circle cx="12" cy="12" r="9.5"/><path d="M7 9.6c3.4-1 7-.7 10 1"/><path d="M7.6 12.7c2.9-.8 5.7-.5 8.1.9"/><path d="M8.2 15.5c2.2-.6 4.4-.4 6.2.7"/>'),
    climate: svg('<path d="M4 16a8 8 0 0 1 16 0"/><line x1="12" y1="16" x2="15.5" y2="10.5"/><circle cx="12" cy="16" r="1.2"/><line x1="4" y1="19.5" x2="20" y2="19.5"/>'),
    private: svg('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>')
  };

  // Page courante → onglet actif.
  var path = location.pathname.replace(/\/+$/, "");
  var file = path.split("/").pop() || "index.html";
  if (file.indexOf(".") === -1) file += ".html";
  var inArchives = /\/archives\//.test(path) || file === "archives.html";
  var active = "";
  if (file === "index.html" && !inArchives && !/\/(hebdo|themes|suivi|decryptages)\//.test(path)) active = "home";
  else if (inArchives || /\/(hebdo|themes|suivi)\//.test(path)) active = "archives";
  else if (file === "recherche.html") active = "archives";  // la recherche se lance depuis « Scénarios »
  else if (file === "a-venir.html" && LANG === "fr") active = "upcoming";
  else if (/\/decryptages(\/|$)/.test(path) && LANG === "fr") active = "decryptages";
  else if (file === "actualite.html" && LANG === "fr") active = "news";
  else if (file === "climat.html" && LANG === "fr" && !SIGNAUX) active = "climate";
  else if (LANG === "fr" && file === "culture.html") active = "culture";
  else if (LANG === "fr" && (file === "le-projet.html" || file === "glossaire.html" || file === "climat.html" || file === "quiz.html")) active = "more";
  else if (file === "le-projet.html") active = "project";
  else if (file === "glossaire.html") active = "glossary";
  else if (file === "newsletter.html" || file === "contact.html" || file === "sources.html") active = "more";

  // Français : 5 éléments (Accueil, Actualité, Scénarios, Monde & Culture, Plus) ; Météo, Glossaire et Le projet passent dans « Plus ».
  // Anglais : pas de page « À venir », on garde les 4 onglets d'origine.
  var tabs = LANG === "fr"
    ? [
        { id: "home", href: root + "index.html", label: T.home },
        { id: "news", href: root + "actualite.html", label: T.news },
        { id: "archives", href: root + "archives.html", label: T.archives },
        SIGNAUX ? { id: "upcoming", href: root + "a-venir.html", label: T.upcoming } : { id: "culture", href: root + "culture.html", label: T.culture }
      ]
    : [
        { id: "home", href: root + "index.html", label: T.home },
        { id: "archives", href: root + "archives.html", label: T.archives },
        { id: "glossary", href: root + "glossaire.html", label: T.glossary },
        { id: "project", href: root + "le-projet.html", label: T.project }
      ];
  var more = [
    LANG === "fr" && SIGNAUX ? { id: "culture", href: root + "culture.html", label: T.culture } : null,
    LANG === "fr" ? { id: "climate", href: root + "climat.html", label: T.climate } : null,
    LANG === "fr" ? { id: "decryptages", href: root + "decryptages/", label: T.decryptages } : null,
    LANG === "fr" ? { id: "glossary", href: root + "glossaire.html", label: T.glossary } : null,
    LANG === "fr" ? { id: "project", href: root + "le-projet.html", label: T.project } : null,
    LANG === "fr" ? null : { id: "press", href: root + "sources.html", label: T.press },
    { id: "newsletter", href: root + "newsletter.html", label: T.newsletter },
    LANG === "fr" ? null : { id: "contact", href: root + "contact.html", label: T.contact },
    LANG === "fr" ? null : { id: "follow", href: root + "index.html#nous-suivre", label: T.follow },
    { id: "spotify", href: "https://open.spotify.com/show/1eycE00I2egdNO50oqeDFQ", label: T.spotify, external: true },
    { id: "private", href: root + "dashboard.html", label: T.private },
    { id: "support", href: "https://buymeacoffee.com/scenario", label: T.support, external: true, gold: true }
  ].filter(Boolean);
  // Pages « journal » (assets/journal.css) : la météo ouvre « Plus », puis les décryptages et le quiz ; sur ordinateur, les pages principales restent visibles dans le menu.
  var JOURNAL = document.documentElement.classList.contains("journal"), EN_VUE = 0;
  if (JOURNAL && LANG === "fr") { more.splice(2, 0, { id: "quiz", href: root + "quiz.html", label: "Le quiz" }); EN_VUE = window.innerWidth < 860 ? 5 : 6;   /* tablette étroite : « Newsletter » passe dans « Plus », jamais seul à la ligne */ }
  ICONS.culture = svg('<path d="M4 9.5 12 4.5l8 5zM6 9.5v8M10 9.5v8M14 9.5v8M18 9.5v8M4 19.5h16"/>'); ICONS.quiz = ""; ICONS.decryptages = ICONS.search;
  if (JOURNAL) {   // barre du bas : cinq dessins au trait, d'une seule couleur ; les trois branches du logo désignent les scénarios
    ICONS.home = svg('<path d="M4 11 12 4l8 7v8.5h-5.5v-6h-5v6H4z"/>');
    ICONS.news = svg('<path d="M4 5h13v14.5H6a2 2 0 0 1-2-2zM17 9h3v8.5a2 2 0 0 1-2 2h-1"/><path d="M7.5 9h6M7.5 12.5h6M7.5 16h4"/>');
    ICONS.archives = svg('<path d="M12 20.5V4.5M12 14.5 5 7.5M12 14.5l7-7"/><path d="M9.4 6.8 12 4.2l2.6 2.6M5 11V7.3h3.7M19 11V7.3h-3.7"/>');
    ICONS.climate = svg('<path d="M8 19.5h9a3.7 3.7 0 0 0 .5-7.4A5.3 5.3 0 0 0 7.3 13 3.3 3.3 0 0 0 8 19.5z"/><path d="M5.2 11.2a4 4 0 0 1 5.6-4.7M8.6 2.5v1.2M3.4 4.6l.9.9M1.8 9.9H3M13.6 4.8l-.8.8"/>');
    ICONS.more = svg('<path d="M4 7h16M4 12h16M4 17h16"/>');
  }

  var css =
    (SIGNAUX ? "" : "nav.topnav a[href$='a-venir.html']{display:none!important}") +   // éditions passées : leur fichier ne change pas
    "#bottom-nav,#bottom-nav-sheet,#bottom-nav-backdrop{display:none}" +
    // Menu du haut sur ordinateur : texte seul, sans icônes, pour que toutes les entrées tiennent sur une ligne.
    "@media (min-width:721px){nav.topnav a svg{display:none!important}}" +
    "@media (min-width:721px){nav.topnav.menu-court{overflow:visible}nav.topnav.menu-court::after{content:none}nav.topnav.menu-court .wrap{overflow:visible;padding-right:24px}" +
    ".menu-plus{position:relative;margin-left:auto}.menu-plus summary{cursor:pointer;list-style:none;font:inherit;color:#a9a89c;white-space:nowrap}.menu-plus summary::-webkit-details-marker{display:none}" +
    ".menu-plus summary::after{content:' \\25BE'}.menu-plus[open] summary,.menu-plus summary:hover{color:#ece7da}" +
    ".menu-plus-l{position:absolute;right:0;top:calc(100% + 12px);z-index:60;min-width:230px;padding:6px;background:#1a212b;border:1px solid #2c3644;border-top:3px solid #cf9d4c;border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.5)}" +
    "nav.topnav.menu-court .wrap .menu-plus summary{font:500 .72rem/1.2 'JetBrains Mono',monospace;letter-spacing:.06em;text-transform:uppercase;padding-top:2px}" +
    "nav.topnav.menu-court .menu-plus-l a,.menu-plus-l button{display:block;width:100%;box-sizing:border-box;margin:0;padding:11px 12px;border:0;background:none;color:#ece7da;font:500 .9rem/1.3 Inter,system-ui,sans-serif;letter-spacing:0;text-transform:none;text-align:left;text-decoration:none;cursor:pointer}" +
    "nav.topnav.menu-court .menu-plus-l a:hover,.menu-plus-l button:hover{color:#cf9d4c}" +
    ".marque nav.menu-court{display:flex;align-items:center;gap:18px}.marque nav.menu-court>a{margin-left:0}.marque nav.menu-court .menu-plus{font-size:14px}nav.topnav.menu-court>a[aria-current],nav.topnav.menu-court .wrap>a[aria-current]{color:#cf9d4c}}" +
    "@media (max-width:720px){" +
    "html.has-bottom-nav nav.topnav{display:none}" +
    "html.has-bottom-nav body{padding-bottom:calc(96px + var(--bn-safe,0px))}" +
    // Capsule flottante : fond sombre translucide, bord fin, onglet actif sur un fond arrondi.
    "#bottom-nav{display:flex;align-items:center;gap:2px;position:fixed;left:12px;right:12px;" +
    "bottom:calc(12px + var(--bn-safe,0px));z-index:9000;height:68px;padding:6px;" +
    "background:rgba(26,33,43,.94);border:1px solid #3a4656;border-radius:999px;" +
    "box-shadow:0 10px 30px rgba(0,0,0,.55);font-family:inherit}" +
    "@supports ((-webkit-backdrop-filter:blur(1px)) or (backdrop-filter:blur(1px))){" +
    "#bottom-nav{background:rgba(26,33,43,.82);-webkit-backdrop-filter:blur(16px) saturate(1.2);backdrop-filter:blur(16px) saturate(1.2)}}" +
    "#bottom-nav a,#bottom-nav button{flex:1 1 auto;min-width:0;height:54px;display:flex;flex-direction:column;" +
    "align-items:center;justify-content:center;gap:3px;position:relative;background:none;border:0;margin:0;" +
    "padding:0 2px;border-radius:999px;color:#a9a89c;text-decoration:none;font:inherit;cursor:pointer;" +
    "transition:background .2s,color .2s;-webkit-tap-highlight-color:transparent}" +
    "#bottom-nav svg{width:22px;height:22px}#bottom-nav a:first-child svg{width:26px;height:26px;margin:-2px 0}" +
    "#bottom-nav .bn-label{font-size:.66rem;letter-spacing:.01em;line-height:1.2;" +
    "max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}" +
    "#bottom-nav a:active,#bottom-nav button:active{color:#ece7da}" +
    "#bottom-nav [aria-current='page'],#bottom-nav button[aria-expanded='true']{color:#cf9d4c;background:#2f3a48}" +
    "#bottom-nav.is-open a[aria-current='page']{color:#a9a89c;background:none}" +
    "#bottom-nav-backdrop{position:fixed;inset:0;z-index:8990;background:rgba(0,0,0,.45)}" +
    "#bottom-nav-backdrop.is-open{display:block}" +
    "#bottom-nav-sheet{position:fixed;left:12px;right:12px;z-index:8995;" +
    "bottom:calc(92px + var(--bn-safe,0px));background:#1a212b;border:1px solid #2c3644;" +
    "border-top:3px solid #cf9d4c;border-radius:12px;padding:6px;box-shadow:0 10px 30px rgba(0,0,0,.5);" +
    "font-family:inherit}" +
    "#bottom-nav-sheet.is-open{display:block}" +
    "#bottom-nav-sheet a{display:flex;align-items:center;gap:14px;padding:14px 12px;border-radius:8px;" +
    "color:#ece7da;text-decoration:none;font-size:.92rem;letter-spacing:.01em}" +
    "#bottom-nav-sheet a+a{border-top:1px solid #2c3644;border-radius:0}" +
    "#bottom-nav-sheet a:active{background:#212a35}" +
    "#bottom-nav-sheet a.is-gold{color:#cf9d4c}" +
    "#bottom-nav-sheet a[aria-current='page']{color:#cf9d4c}" +
    // Le bandeau « Installer l'application » ne doit pas passer sous la barre.
    "html.has-bottom-nav .pwa-install-banner{margin-bottom:calc(96px + var(--bn-safe,0px))}" +
    "}" +
    "@media print{#bottom-nav,#bottom-nav-sheet,#bottom-nav-backdrop{display:none!important}}";

  var style = document.createElement("style");
  style.id = "bottom-nav-style";
  style.textContent = css;
  document.head.appendChild(style);

  function tabHtml(t) {
    return '<a href="' + t.href + '"' + (active === t.id ? ' aria-current="page"' : "") + ">" +
           ICONS[t.id] + '<span class="bn-label">' + t.label + "</span></a>";
  }

  // Ordinateur, en français : le même menu que sur téléphone (4 entrées et « Plus »), sur toutes les pages.
  var haut = document.querySelector("nav.topnav");
  if (haut && LANG === "fr") {
    var boite = haut.querySelector(".wrap") || haut, plus = haut.querySelector("details"), garde = [];
    if (plus) garde = Array.prototype.filter.call(plus.querySelectorAll("#recap-link,#print-page"), Boolean);
    var p2 = document.createElement("details"); p2.className = "menu-plus";
    p2.innerHTML = "<summary>" + T.more + '</summary><div class="menu-plus-l">' + more.slice(EN_VUE).map(function (t) {
      return '<a href="' + t.href + '"' + (t.external ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + t.label + "</a>"; }).join("") + "</div>";
    garde.forEach(function (n) { p2.lastChild.appendChild(n); });
    boite.innerHTML = tabs.concat(more.slice(0, EN_VUE)).map(function (t) { return '<a href="' + t.href + '"' + (active === t.id || active === "more" && t.href === root + file ? ' aria-current="page"' : "") + ">" + t.label + "</a>"; }).join("");
    boite.appendChild(p2); if (plus) plus.remove();
    haut.classList.add("menu-court");
    document.addEventListener("click", function (e) { if (!p2.contains(e.target)) p2.open = false; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") p2.open = false; });
  }

  var nav = document.createElement("nav");
  nav.id = "bottom-nav";
  nav.setAttribute("aria-label", T.nav);
  nav.innerHTML =
    tabs.map(tabHtml).join("") +
    '<button type="button" id="bottom-nav-more" aria-haspopup="true" aria-expanded="false" aria-controls="bottom-nav-sheet"' +
    (active === "more" || active === "decryptages" || active === "climate" ? ' class="is-active"' : "") + ">" +
    ICONS.more + '<span class="bn-label">' + T.more + "</span></button>";

  var sheet = document.createElement("div");
  sheet.id = "bottom-nav-sheet";
  sheet.innerHTML = more.map(function (m) {
    var cur = active === m.id || active === "more" && m.href.indexOf(file) !== -1 && file !== "index.html";
    return '<a href="' + m.href + '"' + (m.gold ? ' class="is-gold"' : "") + (cur ? ' aria-current="page"' : "") +
           (m.external ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" +
           ICONS[m.id] + "<span>" + m.label + "</span></a>";
  }).join("");

  var backdrop = document.createElement("div");
  backdrop.id = "bottom-nav-backdrop";

  function setOpen(open) {
    sheet.classList.toggle("is-open", open);
    backdrop.classList.toggle("is-open", open);
    nav.classList.toggle("is-open", open);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
  }

  document.body.appendChild(backdrop);
  document.body.appendChild(sheet);
  document.body.appendChild(nav);
  document.documentElement.classList.add("has-bottom-nav");

  // Recalage sur la zone réellement visible : au défilement, la barre d'adresse ou la barre système apparaît et disparaît,
  // et une barre « fixe » reste alors décalée vers le bas (libellés coupés quand on descend, retour du 20 octobre 2026).
  // `d` = ce qui dépasse sous la zone visible ; on remonte la barre (et son menu) d'autant. Zoom au pincement : on ne touche à rien.
  var vv = window.visualViewport;
  function recaler() {
    var d = vv && vv.scale <= 1.01 ? document.documentElement.clientHeight - (vv.height + vv.offsetTop) : 0;
    var t = d > 0.5 ? "translateY(" + (-Math.round(d)) + "px)" : "";
    nav.style.transform = t;
    sheet.style.transform = t;
  }
  if (vv) {
    vv.addEventListener("resize", recaler);
    vv.addEventListener("scroll", recaler);
    window.addEventListener("scroll", recaler, { passive: true });
    window.addEventListener("resize", recaler);
    recaler();
  }

  var btn = document.getElementById("bottom-nav-more");
  btn.addEventListener("click", function () { setOpen(!sheet.classList.contains("is-open")); });
  backdrop.addEventListener("click", function () { setOpen(false); });
  sheet.addEventListener("click", function (e) { if (e.target.closest("a")) setOpen(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
  window.addEventListener("pageshow", function () { setOpen(false); });
})();
