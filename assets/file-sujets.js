/*
 * Page « File de sujets » (file-sujets.html) — lecture seule de data/sujets.json.
 *
 * Même porte d'accès que dashboard.html (clé en mémoire locale) : sans elle, la page
 * renvoie vers le tableau de bord. La page lit data/sujets.json ; la seule écriture est le
 * boutons d'un sujet — « Valider » (sujet « à valider »), « Passer en tête de son registre »,
 * « Retirer de la priorité » (pour les anciens sujets en priorité absolue) : ils déclenchent le workflow valider-sujets.yml par l'API GitHub, avec un jeton personnel saisi une fois et gardé dans ce navigateur
 * seulement. Pour le reste, on édite data/sujets.json (ou sujets-prioritaires.md, qui est
 * synchronisé) ; pour compléter les dossiers incomplets, on lance le workflow
 * « Enrichir les dossiers de sujets ».
 *
 * La règle « dossier complet » est la même que scripts/edition/sujets.py (manquants()).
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

  // ---- règle de complétude (miroir de sujets.py) ----
  var MIN_CONTEXTE = 80, MIN_RATIONNEL = 60, MIN_MOTS_CLES = 3;
  function txt(v) {   // un champ mal formé (liste, nombre…) ne doit jamais faire planter la page
    if (Array.isArray(v)) v = v.join(" ; ");
    return typeof v === "string" ? v.trim() : "";
  }
  function manquants(e) {
    var m = [];
    if (!(txt(e.question) || txt(e.titre).slice(-1) === "?")) m.push("question");
    if (txt(e.contexte).length < MIN_CONTEXTE) m.push("contexte");
    if (txt(e.rationnel).length < MIN_RATIONNEL) m.push("rationnel");
    if ((e.mots_cles || []).filter(function (k) { return txt(k); }).length < MIN_MOTS_CLES) m.push("mots-clés");
    return m;
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  // Espace insécable avant « ? ! : ; » : le signe ne passe pas seul à la ligne.
  function typo(s) { return esc(s).replace(/ (?=[?!:;»])/g, "&nbsp;"); }
  var MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  function fmtDate(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    return m ? (+m[3]) + " " + MOIS[+m[2] - 1] + " " + m[1] : "";
  }
  function plur(n, mot) { return n + " " + mot + (n > 1 ? "s" : ""); }

  var NOMS = { priorite_absolue: "Priorité absolue", carte_blanche: "Carte blanche (mardi, sujets libres)", geopolitique: "Géopolitique (lundi)",
    actualite_francaise: "Actu. française (mercredi)", economie: "Économie & finance (jeudi)", sciences: "Sciences (vendredi)",
    culture: "Culture (samedi)", sport: "Sport (dimanche)" };
  function nomSection(sec) { return NOMS[sec.cle] || sec.titre; }
  // Domaine d'un sujet rangé en « Carte blanche », d'après son étiquette (même règle que sujets.py : registre_du_sujet).
  var registresTags = { ordre: [], mots: {} };
  function jetons(texte) {
    return String(texte || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").split(/[^a-z0-9]+/).filter(Boolean);
  }
  function registreDuSujet(e) {
    var segments = String(e.tag || "").split(/[&,\/]/);
    for (var i = 0; i < segments.length; i++) {
      var mots = jetons(segments[i]);
      for (var k = 0; k < registresTags.ordre.length; k++) {
        var cle = registresTags.ordre[k], liste = registresTags.mots[cle] || [];
        if (mots.some(function (m) { return liste.indexOf(m) >= 0; })) return cle;
      }
    }
    return null;
  }
  // Où le bouton « Passer au prochain tour » range le sujet : en tête de sa section, ou, pour la carte blanche,
  // en tête du domaine déduit de son étiquette. null si le domaine est inconnu : pas de bouton (jamais de carte blanche).
  function cibleMonter(s) {
    if (s.sec.cle !== "carte_blanche") return s.sec;
    var cle = registreDuSujet(s.e);
    return sections.filter(function (x) { return x.cle === cle && x.cle !== "priorite_absolue"; })[0] || null;
  }

  // ---- validation par bouton (workflow valider-sujets.yml) ----
  var DEPOT = "loliba92/Scenario", WORKFLOW = "valider-sujets.yml", BRANCHE = "main";
  var JETON_KEY = "scenario-gh-token";          // jeton personnel, gardé dans ce navigateur seulement
  var ATTENTE_KEY = "scenario-sujets-valides";  // validations envoyées mais pas encore publiées sur le site
  var ATTENTE_MS = 20 * 60 * 1000;
  function lire(cle) { try { return localStorage.getItem(cle); } catch (e) { return null; } }
  function ecrire(cle, v) { try { if (v == null) localStorage.removeItem(cle); else localStorage.setItem(cle, v); } catch (e) {} }
  function enAttente() {   // { id: {a: action, t: instant} }
    var m = {}, maintenant = Date.now();
    try { m = JSON.parse(lire(ATTENTE_KEY) || "{}") || {}; } catch (e) { m = {}; }
    Object.keys(m).forEach(function (id) { if (!m[id] || maintenant - m[id].t > ATTENTE_MS) delete m[id]; });
    return m;
  }
  function noterAttente(id, action) { var m = enAttente(); m[id] = { a: action, t: Date.now() }; ecrire(ATTENTE_KEY, JSON.stringify(m)); }
  function message(texte, erreur) {
    var z = document.getElementById("action-statut");
    z.textContent = texte; z.className = "action-statut" + (erreur ? " erreur" : ""); z.hidden = !texte;
  }
  function demanderJeton() {
    var j = window.prompt("Pour valider un sujet depuis cette page, collez un jeton GitHub personnel (une seule fois ; il reste dans ce navigateur).\n\n" +
      "Créez-le sur github.com > Settings > Developer settings > Fine-grained tokens : dépôt " + DEPOT +
      " uniquement, droit « Actions : Read and write », rien d'autre.");
    j = (j || "").trim();
    if (j) ecrire(JETON_KEY, j);
    majPied();
    return j;
  }
  function majPied() { document.getElementById("jeton-zone").hidden = !lire(JETON_KEY); }

  var TEXTES = {
    valider: { envoi: "Envoi de la validation…", ok: "Sujet validé." },
    prioriser: { envoi: "Envoi : passage en priorité absolue…", ok: "Sujet passé en priorité absolue : il sera traité avant tout le reste." },
    deprioriser: { envoi: "Envoi : retrait de la priorité…", ok: "Sujet retiré de la priorité : il retrouve la tête de son registre." },
    retirer: { envoi: "Envoi : retrait du sujet…", ok: "Sujet retiré de la file : il ne sera plus traité et la détection automatique ne le remettra pas." },
    monter: { envoi: "Envoi : remontée en tête de son registre…", ok: "Sujet remonté en tête de son registre et validé : il sera traité à la prochaine édition de ce registre." }
  };
  var CONFIRMATION = {
    retirer: function (id) {
      var s = sujets.filter(function (x) { return x.e.id === id; })[0];
      return "Retirer ce sujet de la file ?\n\n« " + (s ? s.e.titre : id) + " »\n\nIl ne sera plus traité, et la détection automatique ne le remettra pas. " +
        "Une édition déjà publiée n'est jamais touchée.";
    },
    prioriser: "Passer ce sujet en priorité absolue ?\n\nIl sera traité en premier, quel que soit le registre du jour, avant tous les autres sujets.",
    monter: function (id) {
      var s = sujets.filter(function (x) { return x.e.id === id; })[0];
      if (!s) return "Passer ce sujet au prochain tour de son domaine ?";
      var cible = cibleMonter(s);
      if (!cible) return "Ce sujet n'a pas de domaine reconnu.";
      var date = prochaineEdition(cible.cle);
      var texte = "Passer ce sujet en tête de « " + nomCourt(cible) + " » ?\n\nProchain tour : " + date +
        (cible === s.sec ? "" : "\n(Il quitte la carte blanche du mardi.)");
      return texte + "\n\nSi le brief de cette date est déjà préparé, il passera au tour suivant de ce domaine." +
        (s.e.validation === "a_valider" ? "\n\nIl sera validé du même coup." : "");
    }
  };

  function agir(action, id, bouton) {
    var conf = CONFIRMATION[action];
    if (typeof conf === "function") conf = conf(id);
    if (conf && !window.confirm(conf)) return;
    var jeton = lire(JETON_KEY) || demanderJeton();
    if (!jeton) { message("Action annulée : aucun jeton enregistré.", true); return; }
    bouton.disabled = true;
    message(TEXTES[action].envoi);
    fetch("https://api.github.com/repos/" + DEPOT + "/actions/workflows/" + WORKFLOW + "/dispatches", {
      method: "POST",
      headers: { "Accept": "application/vnd.github+json", "Authorization": "Bearer " + jeton, "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: BRANCHE, inputs: { action: action, ids: id } })
    }).then(function (r) {
      if (r.status === 204) {
        var s = sujets.filter(function (x) { return x.e.id === id; })[0];
        if (s) appliquer(s, action);
        noterAttente(id, action);
        message(TEXTES[action].ok + " L'enregistrement dans la file prend une à deux minutes ; le site est mis à jour ensuite.");
        rendreResume(); filtrer();
        return;
      }
      bouton.disabled = false;
      if (r.status === 401) { ecrire(JETON_KEY, null); majPied(); message("Jeton refusé (expiré ou incorrect) : il a été effacé, recliquez pour en saisir un nouveau.", true); }
      else if (r.status === 403 || r.status === 404) message("Accès refusé : le jeton doit couvrir le dépôt " + DEPOT + " avec le droit « Actions : Read and write ».", true);
      else message("GitHub a répondu " + r.status + " : action non envoyée.", true);
    }).catch(function () {
      bouton.disabled = false;
      message("Réseau indisponible : action non envoyée.", true);
    });
  }

  // Sujet d'une section vers une autre, en tête (même règle que sujets.py : _mettre_en_tete).
  function deplacer(s, cible) {
    var i = sujets.indexOf(s);
    sujets.splice(i, 1);
    var pos = sujets.findIndex(function (x) { return x.sec === cible; });
    if (pos < 0) pos = sujets.length;
    s.sec = cible;
    sujets.splice(pos, 0, s);
  }
  function sectionOrigine(id) {   // « economie-… » -> economie ; « actualite-francaise-… » -> actualite_francaise
    return sections.filter(function (sec) {
      return sec.cle !== "priorite_absolue" && id.indexOf(sec.cle.replace(/_/g, "-") + "-") === 0;
    })[0] || null;
  }
  function appliquer(s, action) {   // mêmes effets que sujets.py, sans attendre la publication du site
    if (action === "retirer" && s.e.statut === "a_traiter") {
      var i = sujets.indexOf(s);
      if (i >= 0) sujets.splice(i, 1);
      recalculerProchain();
      return;
    }
    if (action === "valider") s.e.validation = "valide";
    if (action === "monter" && s.sec.cle !== "priorite_absolue" && s.e.statut === "a_traiter" && cibleMonter(s)) {
      s.e.validation = "valide";
      deplacer(s, cibleMonter(s));
    }
    if (action === "prioriser" && s.sec.cle !== "priorite_absolue" && s.e.statut === "a_traiter") {
      s.e.validation = "valide";
      deplacer(s, sections.filter(function (x) { return x.cle === "priorite_absolue"; })[0]);
    }
    if (action === "deprioriser" && s.sec.cle === "priorite_absolue" && s.e.statut === "a_traiter") {
      var o = sectionOrigine(s.e.id);
      if (o) deplacer(s, o);
    }
    recalculerProchain();
  }

  var sujets = [];          // {e, sec, prochain, manque}
  var sections = [];
  var engine = null;

  function recalculerProchain() {
    sections.forEach(function (sec) {
      var premier = true;
      sujets.forEach(function (s) {
        if (s.sec !== sec) return;
        s.prochain = false;
        if (premier && s.e.statut === "a_traiter" && s.e.validation === "valide") { s.prochain = true; premier = false; }
      });
    });
  }

  function preparer(data) {
    sections = data.sections;
    sections.forEach(function (sec) {
      sec.entrees.forEach(function (e) {
        if (e.type !== "sujet") return;
        sujets.push({ e: e, sec: sec, prochain: false, manque: manquants(e) });
      });
    });
    // Actions envoyées il y a peu : le site publié peut ne pas encore les contenir.
    var attente = enAttente();
    sujets.slice().forEach(function (s) { if (attente[s.e.id]) appliquer(s, attente[s.e.id].a); });
    recalculerProchain();
    var core = window.GlossarySearchCore;
    if (core) {
      engine = core.createEngine(sujets.map(function (s) {
        return { term: s.e.titre, def: [s.e.question, s.e.contexte, s.e.rationnel, (s.e.mots_cles || []).join(" ")].filter(Boolean).join(" "), domains: [s.sec.cle] };
      }));
    }
  }

  // ---- réserve par jour et « ce que vous avez à faire » ----
  function rendreResume() {
    var lignes = ['<tr><th>Jour</th><th>Prêts</th><th>À valider</th><th>Dernier publié</th></tr>'];
    sections.forEach(function (sec) {
      var s = sujets.filter(function (x) { return x.sec === sec; });
      var at = s.filter(function (x) { return x.e.statut === "a_traiter"; });
      var pub = s.filter(function (x) { return x.e.statut === "publie"; });
      var dernier = pub.map(function (x) { return x.e.edition || ""; }).sort().pop() || "";
      var prets = at.filter(function (x) { return x.e.validation === "valide"; }).length;
      var tension = prets <= 2 && sec.cle !== "priorite_absolue";
      lignes.push("<tr><td>" + esc(nomSection(sec)) + "</td><td" + (tension ? ' class="bad"' : "") + ">" + prets + "</td><td>" +
        at.filter(function (x) { return x.e.validation === "a_valider"; }).length + "</td><td>" + esc(dernier ? fmtDate(dernier) : "—") + "</td></tr>");
    });
    document.getElementById("registres").innerHTML = lignes.join("");

    var sel = document.getElementById("f-registre");
    var choisi = sel.value;   // la liste est reconstruite après chaque action : on garde le registre choisi
    sel.innerHTML = '<option value="">Tous les registres</option>' + sections.map(function (sec) {
      return '<option value="' + esc(sec.cle) + '">' + esc(nomSection(sec)) + "</option>";
    }).join("");
    sel.value = choisi;
  }

  // Les actions utiles, dans l'ordre : sujets à valider, dossiers incomplets, jours qui n'ont presque plus de sujets prêts.
  function rendreAFaire() {
    var items = [];
    var aTraiter = sujets.filter(function (s) { return s.e.statut === "a_traiter"; });
    var aValider = aTraiter.filter(function (s) { return s.e.validation === "a_valider"; });
    var incomplets = aTraiter.filter(function (s) { return s.manque.length; });
    if (aValider.length) {
      items.push("<li><b>" + plur(aValider.length, "sujet") + " à valider.</b> Ouvrez la fiche, lisez-la, puis appuyez sur « ✓ Valider ce sujet ».<br>" +
        '<button type="button" class="btn" data-voir="a_valider">Voir ' + (aValider.length > 1 ? "ces sujets" : "ce sujet") + "</button></li>");
    }
    if (incomplets.length) {
      items.push("<li><b>" + plur(incomplets.length, "dossier") + " incomplet" + (incomplets.length > 1 ? "s" : "") + ".</b> Lancez le workflow " +
        '<a href="https://github.com/loliba92/Scenario/actions/workflows/enrich-sujets.yml" rel="noopener">« Enrichir les dossiers de sujets »</a>.</li>');
    }
    sections.forEach(function (sec) {
      if (sec.cle === "priorite_absolue") return;
      var prets = aTraiter.filter(function (s) { return s.sec === sec && s.e.validation === "valide"; }).length;
      if (prets > 2) return;
      var jour = prochaineEdition(sec.cle);
      items.push("<li><b>" + esc(nomCourt(sec)) + " : " + (prets ? "plus que " + plur(prets, "sujet") + " prêt" + (prets > 1 ? "s" : "") : "plus aucun sujet prêt") + ".</b> " +
        "Prochain jour concerné\u00a0: " + esc(jour) + (/\.$/.test(jour) ? "" : ".") + " " +
        (prets ? "" : "Sans sujet prêt, la routine en choisit un toute seule dans l'actualité. ") +
        "Pour imposer un sujet, demandez-le à Claude dans la conversation.</li>");
    });
    if (!items.length) items.push('<li class="ok"><b>Rien à faire.</b> Tous les jours ont des sujets prêts.</li>');
    document.getElementById("afaire-liste").innerHTML = items.join("");
  }

  // Sujets déjà préparés (editorial-briefs/AAAA-MM-JJ.json) : définitifs, contrairement aux sujets prévus d'après la file.
  var briefs = {};
  function chargerBriefs() {
    var jour = new Date(), taches = [];
    jour.setHours(12, 0, 0, 0);
    for (var k = 0; k < 4; k++) {
      (function (d) {
        var cle = iso(d);
        taches.push(fetch("editorial-briefs/" + cle + ".json?v=" + Date.now()).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
          var sj = j && j.sujet;
          if (sj && (sj.h1 || sj.titre_propose)) briefs[cle] = { titre: sj.h1 || sj.titre_propose, id: sj.origine_id || "" };
        }).catch(function () {}));
      })(new Date(jour.getTime() + k * 86400000));
    }
    return Promise.all(taches);
  }

  // ---- carte d'un sujet ----
  function champ(titre, contenu, manquant) {
    return '<div class="f"><h3>' + titre + "</h3>" +
      (contenu ? contenu : '<p class="vide">' + (manquant || "Non renseigné") + "</p>") + "</div>";
  }

  function carte(s) {
    var e = s.e;
    var badges = '<span class="badge">' + esc(nomSection(s.sec)) + "</span>";
    if (s.jourPrevu && document.getElementById("f-statut").value === "prochains") badges = '<span class="badge next">' + esc(s.jourPrevu) + "</span>" + badges;
    else if (s.prochain) badges += '<span class="badge next">Prochain</span>';
    if (e.validation === "a_valider") badges += '<span class="badge warn">🔍 À valider</span>';
    if (e.statut === "publie") badges += '<span class="badge ok">Publié' + (e.edition ? " le " + esc(fmtDate(e.edition)) : "") + "</span>";
    if (s.manque.length && e.statut === "a_traiter") badges += '<span class="badge inc">Incomplet · ' + esc(s.manque.join(", ")) + "</span>";

    var corps = "";
    if (txt(e.question) && txt(e.question) !== e.titre) corps += champ("Question à issue ouverte", "<p>" + esc(txt(e.question)) + "</p>");
    corps += champ("Contexte — ce qui se passe", txt(e.contexte) ? "<p>" + esc(txt(e.contexte)) + "</p>" : "");
    corps += champ("Problématique — la question que Scénario cherche à trancher", txt(e.rationnel) ? "<p>" + esc(txt(e.rationnel)) + "</p>" : "");
    if (txt(e.angle)) corps += champ("Angle", "<p>" + esc(txt(e.angle)) + "</p>");
    if (txt(e.a_verifier)) corps += champ("À vérifier avant rédaction", "<p>" + esc(txt(e.a_verifier)) + "</p>");
    corps += champ("Mots-clés pour chercher les articles", (e.mots_cles || []).length ?
      '<div class="chips">' + e.mots_cles.map(function (k) {
        return '<a class="chip" target="_blank" rel="noopener" href="https://news.google.com/search?hl=fr&gl=FR&ceid=FR:fr&q=' + encodeURIComponent(k) + '">' + esc(k) + "</a>";
      }).join("") + "</div>" : "");
    if (e.scenarios) {
      corps += champ("Scénarios (brouillon)", '<div class="scen">' +
        '<div class="favorable"><b>Favorable</b>' + esc(e.scenarios.favorable) + "</div>" +
        '<div class="stable"><b>Stable</b>' + esc(e.scenarios.stable) + "</div>" +
        '<div class="degrade"><b>Dégradé</b>' + esc(e.scenarios.degrade) + "</div></div>");
    }
    if (e.echeance) corps += champ("Échéance", "<p>" + esc(fmtDate(e.echeance.date) || e.echeance.date) + (e.echeance.raison ? " — " + esc(e.echeance.raison) : "") + "</p>");
    if ((e.sources || []).length) {
      corps += champ("Pistes de sources", "<p>" + e.sources.map(function (x) {
        return x.url ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.titre) + "</a>" : esc(x.titre);
      }).join("<br>") + "</p>");
    }
    if (txt(e.note)) corps += champ("Note éditoriale (historique)", '<p class="note">' + esc(e.note) + "</p>");

    var meta = "<code>" + esc(e.id) + "</code>" +
      (e.tag ? " · " + esc(e.tag) : "") +
      (e.origine ? " · origine : " + esc(e.origine) : "") +
      (e.ajoute_le ? " · ajouté le " + esc(fmtDate(e.ajoute_le)) : "") +
      (e.enrichi_le ? " · enrichi le " + esc(fmtDate(e.enrichi_le)) : "");

    return '<details class="sj" data-id="' + esc(e.id) + '"><summary><div class="badges">' + badges + '</div><div class="titre">' + typo(e.titre) +
      '</div></summary><div class="corps">' + corps +
      '<div class="meta">' + meta + '<div class="actions">' +
      (e.validation === "a_valider" && e.statut === "a_traiter" ? '<button type="button" class="btn btn-valider" data-action="valider" data-id="' + esc(e.id) + '">✓ Valider ce sujet</button>' : "") +
      (e.statut === "a_traiter" && s.sec.cle !== "priorite_absolue" && !s.prochain && cibleMonter(s) ? '<button type="button" class="btn btn-prio" data-action="monter" data-id="' + esc(e.id) + '">⬆ Passer au prochain tour · ' + esc(nomCourt(cibleMonter(s))) + " · " + esc(prochaineEdition(cibleMonter(s).cle)) + "</button>" : "") +
      (e.statut === "a_traiter" && s.sec.cle === "priorite_absolue" && sectionOrigine(e.id) ? '<button type="button" class="btn" data-action="deprioriser" data-id="' + esc(e.id) + '">Retirer de la priorité</button>' : "") +
      (e.statut === "a_traiter" ? '<button type="button" class="btn btn-retirer" data-action="retirer" data-id="' + esc(e.id) + '">✕ Retirer ce sujet</button>' : "") +
      "</div></div></div></details>";
  }

  // ---- les 10 prochains (miroir de sujets.py : sujet_du_jour) ----
  // Chaque jour, la routine prend d'abord le premier sujet éligible de « Priorité absolue »,
  // sinon le premier de la rubrique du jour de la semaine. On déroule les jours à venir.
  var REGISTRE_DU_JOUR = ["geopolitique", "carte_blanche", "actualite_francaise", "economie", "sciences", "culture", "sport"]; // lundi → dimanche
  // Mardi : suggestions de lecteurs (carte blanche), puis une section d'actualité en rotation d'une semaine à l'autre
  // (miroir de sujets.py : MARDI_ROTATION et registre_du_mardi).
  var MARDI_ROTATION = ["economie", "actualite_francaise", "geopolitique", "sciences"];
  function semaineIso(d) {
    var t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    t.setUTCDate(t.getUTCDate() + 4 - (t.getUTCDay() || 7));
    return Math.ceil(((t - new Date(Date.UTC(t.getUTCFullYear(), 0, 1))) / 86400000 + 1) / 7);
  }
  function rotationMardi(jour) {
    var n = semaineIso(jour) % MARDI_ROTATION.length;
    return MARDI_ROTATION.slice(n).concat(MARDI_ROTATION.slice(0, n));
  }
  var JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
  function nomCourt(sec) { return nomSection(sec).replace(/ \(.*\)$/, ""); }
  // Prochaine édition d'un registre (même point de départ que prochainsSujets : on part de demain si l'édition du jour est déjà publiée).
  function prochaineEdition(cle) {
    var jour = departJour();
    for (var k = 0; k < 8; k++, jour.setDate(jour.getDate() + 1)) {
      if (REGISTRE_DU_JOUR[(jour.getDay() + 6) % 7] === cle) return JOURS[jour.getDay()] + " " + jour.getDate() + "\u00a0" + MOIS[jour.getMonth()];
    }
    return "prochaine édition du registre";
  }
  function iso(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
  function eligible(s) { return s.e.statut === "a_traiter" && s.e.validation === "valide"; }
  // Point de départ : aujourd'hui, ou demain si l'édition du jour est déjà publiée (sujet marqué publié, ou brief du jour déjà préparé).
  function departJour() {
    var jour = new Date();
    jour.setHours(12, 0, 0, 0);
    if (sujets.some(function (s) { return s.e.edition === iso(jour); }) || briefs[iso(jour)]) jour.setDate(jour.getDate() + 1);
    return jour;
  }
  function prochainsSujets(n) {
    var jour = departJour();
    var pris = {}, res = [];
    Object.keys(briefs).forEach(function (cle) { if (briefs[cle].id) pris[briefs[cle].id] = true; });
    for (var k = 0; k < 60 && res.length < n; k++, jour.setDate(jour.getDate() + 1)) {
      var libelle = JOURS[jour.getDay()] + " " + jour.getDate() + " " + MOIS[jour.getMonth()];
      var brief = briefs[iso(jour)];
      if (brief) {   // sujet déjà préparé : définitif, il passe avant ce que la file laisse prévoir
        res.push({ brief: brief, jour: libelle });
        continue;
      }
      var rub = REGISTRE_DU_JOUR[(jour.getDay() + 6) % 7];
      var choix = null;
      var cles = ["priorite_absolue", rub].concat(rub === "carte_blanche" ? rotationMardi(jour) : []);
      cles.some(function (cle) {
        return sujets.some(function (s) {
          if (s.sec.cle === cle && eligible(s) && !pris[s.e.id]) { choix = s; return true; }
          return false;
        });
      });
      if (choix) {
        pris[choix.e.id] = true;
        res.push({ s: choix, jour: JOURS[jour.getDay()] + " " + jour.getDate() + " " + MOIS[jour.getMonth()] });
      }
    }
    return res;
  }

  function ligneBrief(x) {
    return '<div class="fige"><div class="badges"><span class="badge next">' + esc(x.jour) + '</span><span class="badge ok">Sujet déjà préparé</span></div>' +
      '<div class="titre">' + typo(x.brief.titre) + "</div></div>";
  }

  // « Voir ces sujets » : ouvre la liste des sujets à valider
  function voir(quoi) {
    if (quoi === "a_valider") {
      document.getElementById("f-statut").value = "a_traiter";
      document.getElementById("f-dossier").value = "a_valider";
      document.getElementById("f-registre").value = "";
    }
    filtrer();
    document.getElementById("prochains-titre").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ---- liste filtrée ----
  var prochainsOrdre = [];   // identifiants des 10 prochains, dans l'ordre de parution
  function filtrer() {
    var q = document.getElementById("q").value.trim();
    var reg = document.getElementById("f-registre").value;
    var st = document.getElementById("f-statut").value;
    var dos = document.getElementById("f-dossier").value;

    var dates = null, seq = [];
    if (st === "prochains") {
      dates = {};
      prochainsOrdre = [];
      seq = prochainsSujets(10);
      seq.forEach(function (x) { if (x.s) { dates[x.s.e.id] = x.jour; prochainsOrdre.push(x.s.e.id); } });
    }
    var avecBriefs = dates && !q && !reg && dos === "tous";   // les sujets déjà préparés n'ont ni registre ni dossier à filtrer
    var nbBriefs = avecBriefs ? seq.filter(function (x) { return x.brief; }).length : 0;
    var liste = sujets.filter(function (s) {
      if (reg && s.sec.cle !== reg) return false;
      if (dates) { if (!dates[s.e.id]) return false; s.jourPrevu = dates[s.e.id]; }
      else if (st !== "tous" && s.e.statut !== st) return false;
      if (dos === "incomplet" && !s.manque.length) return false;
      if (dos === "complet" && s.manque.length) return false;
      if (dos === "a_valider" && s.e.validation !== "a_valider") return false;
      return true;
    });

    var ordonne = liste;
    if (dates) ordonne = liste.sort(function (a, b) { return prochainsOrdre.indexOf(a.e.id) - prochainsOrdre.indexOf(b.e.id); });
    if (q && engine) {
      var res = engine.search(q, { flat: true, minRelated: 9 });
      var rang = {};
      res.direct.forEach(function (x, i) { rang[x.i] = i; });
      ordonne = liste.filter(function (s) { return rang[sujets.indexOf(s)] !== undefined; })
        .sort(function (a, b) { return rang[sujets.indexOf(a)] - rang[sujets.indexOf(b)]; });
    }

    document.getElementById("compte").textContent = plur(ordonne.length + nbBriefs, "sujet") +
      (q ? " pour « " + q + " »" : "");
    var titre = document.getElementById("prochains-titre"), note = document.getElementById("prochains-note");
    titre.textContent = st === "prochains" ? "Les prochains jours" : st === "publie" ? "Déjà publiés" : st === "a_traiter" ? "Tous les sujets en attente" : "Tous les sujets";
    note.hidden = st !== "prochains";
    var zone = document.getElementById("liste");
    if (!ordonne.length && !nbBriefs) { zone.innerHTML = '<p class="vide-liste">Aucun sujet ne correspond.</p>'; return; }

    var html = "", dernier = null;
    if (dates && !q) {   // dans l'ordre des jours : sujets déjà préparés (définitifs) et sujets prévus d'après la file
      var gardes = {};
      ordonne.forEach(function (s) { gardes[s.e.id] = s; });
      seq.forEach(function (x) {
        if (x.brief) { if (avecBriefs) html += ligneBrief(x); }
        else if (gardes[x.s.e.id]) html += carte(x.s);
      });
      zone.innerHTML = html;
      return;
    }
    ordonne.forEach(function (s) {
      if (dates) { html += carte(s); return; }
      if (!q && s.sec !== dernier) {
        html += '<h2 class="groupe">' + esc(nomSection(s.sec)) + "</h2>";
        if (s.sec.cle === "carte_blanche") html += '<p class="groupe-note">Le mardi n\'a pas de domaine imposé. On y range les sujets proposés par les lecteurs et les sujets très chauds repérés par la veille, qui ne peuvent pas attendre le tour de leur domaine. Le bouton « Passer au prochain tour » les met en tête de leur domaine (il n’apparaît que si le domaine est reconnu).</p>';
        dernier = s.sec;
      }
      html += carte(s);
    });
    zone.innerHTML = html;
  }

  // ---- actions ----
  document.addEventListener("click", function (ev) {
    var vo = ev.target.closest("[data-voir]");
    if (vo) { voir(vo.getAttribute("data-voir")); return; }
    var v = ev.target.closest("[data-action]");
    if (v) { agir(v.getAttribute("data-action"), v.getAttribute("data-id"), v); return; }
    if (ev.target.closest("#oublier-jeton")) { ecrire(JETON_KEY, null); majPied(); message("Jeton effacé de ce navigateur."); return; }
  });

  var minuteur = null;
  ["f-registre", "f-statut", "f-dossier"].forEach(function (id) { document.getElementById(id).addEventListener("change", filtrer); });
  document.getElementById("q").addEventListener("input", function () { clearTimeout(minuteur); minuteur = setTimeout(filtrer, 150); });

  majPied();
  var tags = fetch("data/registres-tags.json?v=" + Date.now()).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  fetch("data/sujets.json?v=" + Date.now()).then(function (r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function (data) {
    return tags.then(function (t) { if (t && t.ordre && t.mots) registresTags = t; return data; });
  }).then(function (data) {
    preparer(data);
    return chargerBriefs();
  }).then(function () {
    rendreResume();
    rendreAFaire();
    filtrer();
  }).catch(function (err) {
    document.getElementById("compte").textContent = "La page n'a pas pu s'afficher" + (err && err.message ? " (" + err.message + ")" : "") + ".";
    if (window.console) console.error(err);
  });
})();
