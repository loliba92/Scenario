/* La dernière vidéo du soir, lue sur le site (propriétaire, 31 décembre 2026), dans le cadre de « 30 secondes chrono ».
   Sans ce programme, le lien ouvre simplement la vidéo. Fichiers et date : scripts/social/video_site.py. */
(function () {
  "use strict";
  var boite = null, lien = null;
  function retirer() {
    if (!boite) return;
    boite.querySelector("video").pause(); boite.remove(); boite = null;
    document.documentElement.classList.remove("chrono-ouvert");
    if (lien) lien.focus({ preventScroll: true });
  }
  function ouvrir(l) {
    lien = l;
    boite = document.createElement("div");
    boite.className = "chrono"; boite.tabIndex = -1;
    boite.setAttribute("role", "dialog"); boite.setAttribute("aria-modal", "true"); boite.setAttribute("aria-label", "La vidéo");
    boite.innerHTML = '<div class="ch-haut"><p><strong>La vidéo</strong> <span class="ch-cpt"></span></p><button type="button" class="ch-l ch-fermer">Fermer</button></div>' +
      '<div class="ch-barre"></div><div class="vd"><video controls playsinline></video></div><p class="vd-c"></p>';
    boite.querySelector(".ch-cpt").textContent = l.querySelector("small").textContent;
    boite.querySelector(".vd-c").textContent = l.dataset.credits ? "Photos\u00a0: " + l.dataset.credits : "";
    var v = boite.querySelector("video");
    v.poster = l.dataset.affiche; v.src = l.getAttribute("href");
    document.body.append(boite);
    document.documentElement.classList.add("chrono-ouvert");
    boite.querySelector(".ch-fermer").onclick = function () { history.back(); };
    history.pushState({ video: 1 }, "");                     // le bouton « retour » du téléphone ferme la vidéo
    boite.focus({ preventScroll: true });
    var lecture = v.play();
    if (lecture) lecture.catch(function () {});              // refusée par le navigateur : le bouton de lecture reste
    if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({ path: "video/ouverte", title: "La vidéo : ouverte", event: true });
  }
  document.querySelectorAll(".jeu-video").forEach(function (l) {
    l.addEventListener("click", function (t) { if (t.ctrlKey || t.metaKey || t.shiftKey || boite) return; t.preventDefault(); ouvrir(l); });
  });
  window.addEventListener("popstate", retirer);
  document.addEventListener("keydown", function (t) {
    if (!boite) return;
    if (t.key === "Escape") history.back();
    else if (t.key === "Tab") {                              // la touche Tab reste dans la vidéo
      var b = [boite.querySelector(".ch-fermer"), boite.querySelector("video")];
      t.preventDefault(); b[(b.indexOf(document.activeElement) + 1) % 2].focus();
    }
  });
})();
