/* L'actualité : combien de lecteurs partent lire l'article d'un journal, et chez lequel (demande du propriétaire, 28 décembre 2026).
   Un événement anonyme par journal dans GoatCounter (« clic-presse/lemonde.fr »), sans cookie ni donnée sur le lecteur. Le lien n'est ni modifié ni ralenti.
   Lu chaque jour par scripts/seo/update_audience.py, affiché dans le tableau de bord. */
(function () {
  "use strict";
  function compter(e) {
    if (e.type === "auxclick" && e.button !== 1) return;                 // clic du milieu : nouvel onglet ; clic droit : rien
    var lien = e.target.closest && e.target.closest("main a[href^='http']");
    if (!lien || lien.hostname === location.hostname || /(^|\.)lesscenarios\.fr$/.test(lien.hostname)) return;
    if (!window.goatcounter || !window.goatcounter.count) return;        // statistiques bloquées par le lecteur : on respecte son choix
    var site = lien.hostname.replace(/^www\./, "");
    window.goatcounter.count({ path: "clic-presse/" + site, title: "Clic vers " + site, event: true });
  }
  document.addEventListener("click", compter);
  document.addEventListener("auxclick", compter);
})();
