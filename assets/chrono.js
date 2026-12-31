/* « 30 secondes chrono » : les cartes d'un décryptage ou du scénario du jour, un écran à la fois (propriétaire, 31 décembre 2026). Un seul sujet, alors qu'« On rembobine » parcourt la semaine.
   Textes et photo : <script id="chrono"> dans la page (decryptage_publication.poser_chrono). S'ouvre aussi par l'adresse, avec #30-secondes. */
(function () {
  "use strict";
  var source = document.getElementById("chrono"), bouton = document.querySelector(".art-chrono");
  if (!source || !bouton) return;
  var d = JSON.parse(source.textContent), P = d.pages, ANCRE = "#30-secondes", page = location.pathname + location.search;
  var boite = null, i = 0, ajoutee = false, vuJusquAuBout = false, x0 = 0, y0 = 0;
  function el(nom, classe, texte) { var n = document.createElement(nom); if (classe) n.className = classe; if (texte) n.textContent = texte; return n; }
  function titre(t) {                                      // « au-dessus », « va-t-il » ne se coupent pas en fin de ligne
    var h = el("h2");
    t.split(/(\S+-\S+)/).forEach(function (m, k) { if (!(k % 2)) h.append(m); else { var s = el("span", "", m); s.style.whiteSpace = "nowrap"; h.append(s); } });
    return h;
  }
  function compter(quoi) { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({ path: "chrono/" + quoi, title: "30 secondes chrono : " + quoi, event: true }); }
  function q(s) { return boite.querySelector(s); }
  function partager() {
    var url = location.origin + page, b = q(".ch-part");
    function copier() {
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(function () { b.textContent = "Lien copié"; }, function () { window.prompt("Copiez ce lien :", url); });
      else window.prompt("Copiez ce lien :", url);
    }
    if (navigator.share) navigator.share({ title: P[0].titre, url: url }).catch(function (err) { if (!err || err.name !== "AbortError") copier(); });
    else copier();
  }
  function remplir(txt, n) {
    var p = P[n], corps = el("div", "ch-page");
    if (p.label) corps.append(el("p", "ch-label", p.label));
    if (p.titre) corps.append(titre(p.titre));
    corps.append(el("p", "", p.texte));
    if (n === P.length - 1) { var b = el("button", "ch-l ch-part", "Partager"); b.type = "button"; b.onclick = partager; corps.append(b); }
    txt.replaceChildren(corps);
    return corps;
  }
  function aller(n) {
    if (n < 0 || n >= P.length) return;
    var fin = n === P.length - 1;
    remplir(q(".ch-txt"), n).classList.add(n < i ? "ch-avant" : "ch-apres");
    i = n;
    q(".ch-barre span").style.width = (n + 1) / P.length * 100 + "%";
    q(".ch-cpt").textContent = (n + 1) + " sur " + P.length;
    q(".ch-prec").disabled = !n;
    q(".ch-suiv").textContent = fin ? d.fin || "Lire le décryptage" : "Suivant";
    q(".ch-suiv").classList.toggle("ch-l", fin);
    q(".ch-scene").scrollTop = 0;
    if (fin && !vuJusquAuBout) { vuJusquAuBout = true; compter("lu-en-entier"); }
  }
  function mesurer() {                                    // la photo garde la même taille d'un écran à l'autre
    var t = q(".ch-txt"), m = 0;
    t.style.minHeight = "";
    if (innerWidth < 900) for (var n = 0; n < P.length; n++) { remplir(t, n); m = Math.max(m, t.offsetHeight); }
    t.style.minHeight = m ? m + "px" : "";
  }
  function ouvrir() {
    if (boite) return;
    boite = el("div", "chrono");
    boite.setAttribute("role", "dialog"); boite.setAttribute("aria-modal", "true"); boite.setAttribute("aria-label", "30 secondes chrono");
    boite.innerHTML = '<div class="ch-haut"><p><strong>30 secondes chrono</strong> <span class="ch-cpt"></span></p><button type="button" class="ch-l ch-fermer">Fermer</button></div>' +
      '<div class="ch-barre"><span></span></div><div class="ch-scene"><figure><img alt=""></figure><div class="ch-txt" aria-live="polite"></div></div>' +
      '<div class="ch-bas"><button type="button" class="ch-prec">Précédent</button><button type="button" class="ch-suiv"></button></div>';
    q("img").src = document.querySelector(".art figure img, .ed-photo img").src;
    if (d.cadrage) q("img").style.objectPosition = d.cadrage;
    document.body.append(boite);
    document.documentElement.classList.add("chrono-ouvert");
    q(".ch-fermer").onclick = fermer;
    q(".ch-prec").onclick = function () { aller(i - 1); };
    q(".ch-suiv").onclick = function () { if (i === P.length - 1) fermer(); else aller(i + 1); };
    boite.addEventListener("touchstart", function (t) { x0 = t.touches[0].clientX; y0 = t.touches[0].clientY; }, { passive: true });
    boite.addEventListener("touchend", function (t) {
      var x = t.changedTouches[0].clientX - x0, y = t.changedTouches[0].clientY - y0;
      if (Math.abs(x) > 45 && Math.abs(x) > Math.abs(y)) aller(i + (x < 0 ? 1 : -1));
    }, { passive: true });
    mesurer(); i = 0; aller(0);
    boite.tabIndex = -1; boite.focus({ preventScroll: true });
    compter("ouvert");
  }
  function retirer() {
    if (!boite) return;
    boite.remove(); boite = null; ajoutee = false;
    document.documentElement.classList.remove("chrono-ouvert");
    bouton.focus({ preventScroll: true });
  }
  function fermer() { if (ajoutee) history.back(); else { history.replaceState(null, "", page); retirer(); } }
  bouton.hidden = false;
  bouton.onclick = function () { history.pushState(null, "", page + ANCRE); ouvrir(); ajoutee = true; };
  window.addEventListener("popstate", function () { if (location.hash === ANCRE) ouvrir(); else retirer(); });     // le bouton « retour » du téléphone ferme les cartes
  window.addEventListener("resize", function () { if (boite) { var n = i; mesurer(); aller(n); } });
  document.addEventListener("keydown", function (t) {
    if (!boite) return;
    if (t.key === "ArrowRight") aller(i + 1); else if (t.key === "ArrowLeft") aller(i - 1); else if (t.key === "Escape") fermer();
    else if (t.key === "Tab") {                            // la touche Tab reste dans les cartes
      var b = Array.from(boite.querySelectorAll("button:not(:disabled)")), k = b.indexOf(document.activeElement);
      t.preventDefault(); b[(k + (t.shiftKey ? -1 : 1) + b.length) % b.length].focus();
    }
  });
  if (location.hash === ANCRE) ouvrir();
})();
