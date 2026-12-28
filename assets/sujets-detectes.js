/*
 * Page « Sujets détectés » (sujets-detectes.html) — lecture seule de data/veille-candidats.json,
 * le fichier réécrit à chaque passage de la veille par flux (scripts/edition/alimenter_depuis_flux.py).
 *
 * Même porte d'accès que dashboard.html et file-sujets.html (même clé en mémoire locale) :
 * sans elle, la page renvoie vers le tableau de bord. Aucune écriture : pour valider ou
 * reprioriser un sujet retenu, on passe par la page « File de sujets ».
 */
(function () {
  "use strict";

  // ---- porte d'accès (copie de dashboard.html : même hash, même clé) ----
  var HASH = "a9d52f2653bec32bf7f3b688832f285b663ae56d4ee30acb3d57122725bcfad3";
  var STORAGE_KEY = "scenario-dash-auth";
  var ok = false;
  try { ok = localStorage.getItem(STORAGE_KEY) === HASH; } catch (e) { ok = false; }
  var verrou = document.getElementById("verrou");
  var app = document.getElementById("app");
  if (!ok) { verrou.hidden = false; return; }
  app.hidden = false;

  // ---- petits outils ----
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  // Espace insécable avant « ? ! : ; » : le signe ne passe pas seul à la ligne.
  function typo(s) { return esc(s).replace(/ (?=[?!:;»])/g, "&nbsp;"); }
  function plur(n, mot, pluriel) { return n + " " + (n > 1 ? (pluriel || mot + "s") : mot); }
  function sansAccent(s) { return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function lienSur(u) { return /^https?:\/\//i.test(u || "") ? u : ""; }
  var MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
  function fmtJour(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? (+m[3] === 1 ? "1er" : +m[3]) + " " + MOIS[+m[2] - 1] + " " + m[1] : "";
  }
  function fmtRecent(iso) {
    var d = new Date(iso || "");
    if (isNaN(d.getTime())) return "";
    try {
      return new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Paris" })
        .format(d).replace(":", " h ");
    } catch (e) { return ""; }
  }

  // ---- libellés (mêmes noms de domaines que la file de sujets) ----
  var DOMAINES = {
    geopolitique: "Géopolitique", france: "Actu. française", economie: "Économie & finance",
    sciences: "Sciences", culture: "Culture", sport: "Sport", aucun: "Hors domaine"
  };
  function nomDomaine(c) { return DOMAINES[c || "aucun"] || c; }

  // Numéro de porte → raison courte, en langage courant.
  var PORTES = {
    1: "Trop peu de sources",
    2: "Pas un sujet à trois scénarios",
    3: "Dossier incomplet",
    4: "Déjà traité (doublon)",
    5: "Thème déjà très présent",
    6: "File déjà bien remplie"
  };
  var NOM_CRITERES = [
    ["couverture", "Couverture", 40], ["diversite", "Diversité", 10], ["profondeur", "Profondeur", 20],
    ["fraicheur", "Fraîcheur", 15], ["nouveaute", "Nouveauté", 15]
  ];

  // Sépare « porte 2 : texte » en { porte, texte }.
  function lireMotif(c) {
    if (c.decision === "ajouté") return { porte: 0, label: "Retenu", texte: "" };
    var m = /^porte\s+(\d)\s*:\s*(.*)$/i.exec(c.motif || "");
    if (m) return { porte: +m[1], label: PORTES[+m[1]] || "Écarté", texte: m[2] };
    return { porte: 9, label: "Écarté", texte: c.motif || "" };
  }

  var cands = [], etat = { decision: "tous", domaine: "tous", porte: "tous", q: "" };
  var liste = document.getElementById("liste");

  // ---- résumé ----
  function dessinerResume(d) {
    var retenus = cands.filter(function (c) { return c.decision === "ajouté"; }).length;
    var src = d.sources || {};
    document.getElementById("passage").textContent = "Dernier passage : " + (fmtJour(d.genere_le) || "date inconnue");
    document.getElementById("stats").innerHTML =
      '<div class="stat"><b>' + (src.articles_lus || 0).toLocaleString("fr-FR") + '</b><span>articles lus</span></div>' +
      '<div class="stat"><b>' + cands.length + '</b><span>sujets examinés</span></div>' +
      '<div class="stat ok"><b>' + retenus + '</b><span>retenus</span></div>' +
      '<div class="stat"><b>' + (cands.length - retenus) + '</b><span>écartés</span></div>';
    var panne = src.en_panne || [];
    var el = document.getElementById("panne");
    if (panne.length) {
      el.hidden = false;
      el.innerHTML = "<b>" + plur(panne.length, "source muette", "sources muettes") + "</b> sur " + (src.configurees || "?") + " : " + esc(panne.join(", ")) + ".";
    }
  }

  // ---- raisons d'écart (boutons de filtre) ----
  function dessinerMotifs() {
    var comptes = {};
    cands.forEach(function (c) {
      var m = lireMotif(c);
      if (m.porte) comptes[m.porte] = (comptes[m.porte] || 0) + 1;
    });
    var cles = Object.keys(comptes).map(Number).sort(function (a, b) { return comptes[b] - comptes[a]; });
    var html = cles.map(function (p) {
      var nom = PORTES[p] || "Autre raison";
      return '<li><button type="button" data-porte="' + p + '" aria-pressed="false"><b>' + comptes[p] + '</b>' + esc(nom) + '</button></li>';
    }).join("");
    document.getElementById("motifs").innerHTML = html;
  }

  function remplirDomaines() {
    var vus = {};
    cands.forEach(function (c) { vus[c.domaine || "aucun"] = 1; });
    var sel = document.getElementById("f-domaine");
    var ordre = ["geopolitique", "france", "economie", "sciences", "culture", "sport", "aucun"];
    sel.innerHTML = '<option value="tous">Tous les domaines</option>' + ordre.filter(function (k) { return vus[k]; })
      .map(function (k) { return '<option value="' + k + '">' + esc(nomDomaine(k)) + '</option>'; }).join("");
  }

  // ---- une carte ----
  function barres(score) {
    return '<div class="barres">' + NOM_CRITERES.map(function (k) {
      var v = Number(score && score[k[0]]) || 0;
      var pct = Math.max(0, Math.min(100, Math.round(v / k[2] * 100)));
      return '<div class="barre"><span>' + k[1] + '</span><i><u style="width:' + pct + '%"></u></i><em>' + String(v).replace(".", ",") + '/' + k[2] + '</em></div>';
    }).join("") + '</div>';
  }
  function carte(c) {
    var m = lireMotif(c), retenu = c.decision === "ajouté", dos = c.dossier || {};
    var titre = retenu && (dos.question || dos.accroche) ? (dos.question || dos.accroche) : c.titre_brut;
    var total = c.score && c.score.total != null ? String(c.score.total).replace(".", ",") : "—";
    var nbMedias = (c.medias || []).length;
    var h = '<details class="sj' + (retenu ? " retenu" : "") + '"><summary><div class="badges">' +
      (retenu ? '<span class="badge ok">Retenu</span>' : '<span class="badge">' + esc(m.label) + '</span>') +
      '<span class="badge">' + esc(nomDomaine(c.domaine)) + '</span>' +
      '<span class="badge score">' + total + ' / 100</span>' +
      '<span class="badge">' + plur(nbMedias, "média") + '</span></div>' +
      '<div class="titre">' + typo(titre) + '</div>' +
      (!retenu && m.texte ? '<p class="raison">' + typo(m.texte) + '</p>' : '') +
      '</summary><div class="corps">';
    if (retenu) {
      if (dos.question && c.titre_brut !== dos.question) h += '<div class="f"><h3>Titre d\'origine dans la presse</h3><p>' + typo(c.titre_brut) + '</p></div>';
      var sc = dos.scenarios || {};
      var nomsSc = [["favorable", "Favorable"], ["stable", "Stable"], ["degrade", "Dégradé"]].filter(function (k) { return sc[k[0]]; });
      if (nomsSc.length) {
        h += '<div class="f"><h3>Trois scénarios (brouillon)</h3><ul>' + nomsSc.map(function (k) {
          return '<li><strong>' + k[1] + ' —</strong> ' + typo(sc[k[0]]) + '</li>';
        }).join("") + '</ul></div>';
      }
      if ((dos.mots_cles || []).length) {
        h += '<div class="f"><h3>Mots-clés</h3><div class="chips">' + dos.mots_cles.map(function (k) { return '<span class="chip">' + esc(k) + '</span>'; }).join("") + '</div></div>';
      }
    } else if (m.texte) {
      h += '<div class="f"><h3>Pourquoi écarté</h3><p>' + typo(m.texte) + '</p></div>';
    }
    if (nbMedias) {
      h += '<div class="f"><h3>Médias qui en parlent</h3><div class="chips">' + c.medias.map(function (k) { return '<span class="chip">' + esc(k) + '</span>'; }).join("") + '</div></div>';
    }
    var arts = (c.articles || []).filter(function (a) { return lienSur(a.lien); });
    var vu = {};
    arts = arts.filter(function (a) { if (vu[a.lien]) return false; vu[a.lien] = 1; return true; });
    if (arts.length) {
      h += '<div class="f"><h3>Articles de départ</h3><ul>' + arts.slice(0, 8).map(function (a) {
        return '<li><a href="' + esc(lienSur(a.lien)) + '" target="_blank" rel="noopener noreferrer">' + esc(a.titre || a.lien) + '</a> <span>— ' + esc(a.source || "") + '</span></li>';
      }).join("") + '</ul></div>';
    }
    h += '<div class="f"><h3>Note détaillée</h3>' + barres(c.score) + '</div>';
    var recent = fmtRecent(c.date_la_plus_recente);
    if (recent) h += '<div class="f"><h3>Dernier article</h3><p>' + esc(recent) + '</p></div>';
    if (retenu) h += '<a class="btn-file" href="file-sujets.html">Voir dans la file de sujets</a>';
    return h + '</div></details>';
  }

  // ---- affichage filtré ----
  function visible(c) {
    var m = lireMotif(c);
    if (etat.decision !== "tous" && c.decision !== etat.decision) return false;
    if (etat.domaine !== "tous" && (c.domaine || "aucun") !== etat.domaine) return false;
    if (etat.porte !== "tous" && String(m.porte) !== etat.porte) return false;
    if (etat.q) {
      var bloc = sansAccent([c.titre_brut, (c.dossier || {}).question, (c.medias || []).join(" "), c.motif].join(" "));
      if (!etat.q.split(/\s+/).every(function (w) { return bloc.indexOf(w) >= 0; })) return false;
    }
    return true;
  }
  function afficher() {
    var ok = cands.filter(visible);
    document.getElementById("compte").textContent = ok.length === cands.length
      ? plur(ok.length, "sujet détecté", "sujets détectés")
      : plur(ok.length, "sujet affiché", "sujets affichés") + " sur " + cands.length;
    if (!ok.length) { liste.innerHTML = '<p class="vide-liste">Aucun sujet ne correspond à ces filtres.</p>'; return; }
    var ret = ok.filter(function (c) { return c.decision === "ajouté"; });
    var ecart = ok.filter(function (c) { return c.decision !== "ajouté"; });
    var h = "";
    if (ret.length) h += '<h2 class="groupe">Retenus pour la file (' + ret.length + ')</h2>' + ret.map(carte).join("");
    if (ecart.length) h += '<h2 class="groupe">Écartés (' + ecart.length + '), du mieux noté au moins bien noté</h2>' + ecart.map(carte).join("");
    liste.innerHTML = h;
  }

  // ---- branchements ----
  document.getElementById("q").addEventListener("input", function (e) { etat.q = sansAccent(e.target.value).trim(); afficher(); });
  document.getElementById("f-decision").addEventListener("change", function (e) { etat.decision = e.target.value; afficher(); });
  document.getElementById("f-domaine").addEventListener("change", function (e) { etat.domaine = e.target.value; afficher(); });
  document.getElementById("motifs").addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("button[data-porte]");
    if (!b) return;
    var actif = b.getAttribute("aria-pressed") === "true";
    Array.prototype.forEach.call(document.querySelectorAll("#motifs button"), function (x) { x.setAttribute("aria-pressed", "false"); });
    etat.porte = actif ? "tous" : b.getAttribute("data-porte");
    if (!actif) {
      b.setAttribute("aria-pressed", "true");
      etat.decision = "écarté";
      document.getElementById("f-decision").value = "écarté";
    }
    afficher();
  });

  fetch("data/veille-candidats.json?v=" + Date.now()).then(function (r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function (d) {
    cands = (d.candidats || []).slice().sort(function (a, b) { return (a.rang || 0) - (b.rang || 0); });
    dessinerResume(d);
    dessinerMotifs();
    remplirDomaines();
    afficher();
  }).catch(function () {
    liste.innerHTML = '<p class="vide-liste">Impossible de lire <code>data/veille-candidats.json</code>. Rechargez la page ; si le problème continue, la veille n\'a peut-être pas encore tourné.</p>';
  });
})();
