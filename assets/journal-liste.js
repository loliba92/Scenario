/* Listes des pages « journal » (Scénarios, matières, Revue de presse) : recherche et choix d'une matière.
   Éléments : [data-item] (avec data-domain), rangés dans des groupes [data-groupe] (jour ou mois, repliables). */
(function () {
  "use strict";
  var outils = document.querySelector("[data-outils]"), q = document.getElementById("liste-q"), d = document.getElementById("liste-d");
  if (!outils || !q) return;
  outils.hidden = false;
  var net = function (s) { return s.normalize("NFD").replace(/[\u0300-\u036f\u2060]/g, "").replace(/[\u2019\u00a0]/g, function (c) { return c === "\u00a0" ? " " : "'"; }).toLowerCase(); };
  var groupes = [].map.call(document.querySelectorAll("[data-groupe]"), function (g) {
    return { el: g, ouvert: g.open, items: [].map.call(g.querySelectorAll("[data-item]"), function (i) { return { el: i, domaine: i.getAttribute("data-domain") || "", texte: net(i.textContent) }; }) };
  });
  var rien = document.getElementById("liste-rien"), etat = document.getElementById("liste-etat"), attente;
  function trier() {
    var mots = net(q.value).split(/\s+/).filter(Boolean), dom = d ? d.value : "", total = 0, filtre = mots.length > 0 || dom !== "";
    groupes.forEach(function (g) {
      var n = 0;
      g.items.forEach(function (i) {
        var ok = (!dom || i.domaine === dom) && mots.every(function (m) { return i.texte.indexOf(m) !== -1; });
        i.el.hidden = !ok; if (ok) n++;
      });
      [].forEach.call(g.el.querySelectorAll("[data-jour]"), function (j) { j.hidden = !j.querySelector("[data-item]:not([hidden])"); });
      g.el.hidden = !n; total += n;
      if ("open" in g.el) g.el.open = filtre ? n > 0 : g.ouvert;
      var nb = g.el.querySelector("[data-nb]"); if (nb) nb.textContent = n;
    });
    if (rien) { rien.hidden = total > 0; var a = rien.querySelector("a[data-suite]"); if (a) a.href = "recherche.html?q=" + encodeURIComponent(q.value.trim()); }
    if (etat) etat.textContent = filtre ? total + (total > 1 ? " résultats" : " résultat") : "";
  }
  q.addEventListener("input", function () { clearTimeout(attente); attente = setTimeout(trier, 120); });
  if (d) d.addEventListener("change", trier);
  trier();
  // Un lien vers un jour précis (sources.html#2026-12-22) ouvre son groupe.
  var cible = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (cible) { var p = cible.closest("details"); if (p) p.open = true; cible.scrollIntoView(); }
})();
