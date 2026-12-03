# Rapport Search Console

Site `sc-domain:lesscenarios.fr` · données Google du 2026-11-03 au 2026-11-30 · synchronisé le 2026-12-03 (les chiffres de Google ont ~3 jours de retard).

**Verdict : CRITIQUE** — 1 édition de plus de 7 jours est inconnue de Google (sur 33 pages inspectées). Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours.

## Chiffres (28 jours)

- 8 clics, 326 impressions, taux de clic 2,5 %, position moyenne 12,7.
- Pages indexées : 30 sur 33 inspectées ; éditions inconnues de Google : 2 (dont 1 de plus de 7 jours).
- Requêtes : 21 (dont 7 avec le nom du site).
- Tendance (14 jours, jusqu'au 2026-11-30) : impressions 190 contre 136, clics 6 contre 2.

## À résoudre — critique

- 1 édition de plus de 7 jours est inconnue de Google (sur 33 pages inspectées). **Action** : Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours. **Agent à envoyer** : seo-technical + seo-sitemap. **Mission** : Diagnostiquer pourquoi ces éditions restent inconnues de Google : profondeur de clics depuis l'accueil, liens internes vers les éditions récentes, structure et dates du plan du site, robots.txt, vitesse. Rendre un plan correctif chiffré, classé par impact.

## À résoudre — important

- Rien.

## À surveiller

- Pages en première page de Google sans aucun clic : `/`, `/archives/2026-10-03.html`, `/en/archives/2026-09-24.html`, `/en/archives/2026-10-17.html`. **Action** : Titre ou description à rendre plus incitatif. **Agent à envoyer** : seo-content. **Mission** : Réécrire titre et description de ces pages (liste dans le rapport), puis vérifier la cohérence avec le contenu.
- L'adresse `/index.html` apparaît dans Google en plus de `/`. **Action** : Vérifier la balise canonique de l'accueil. **Agent à envoyer** : seo-technical. **Mission** : Vérifier la canonique de l'accueil, les redirections et les liens internes qui pointent vers /index.html.
- 1 page : Google connaît l'adresse mais ne l'a pas encore explorée ou retenue (`/en/archives/2026-12-03.html`). **Action** : Renforcer les liens internes vers la page, enrichir son contenu, demander l'indexation. **Agent à envoyer** : seo-content. **Mission** : Comprendre pourquoi Google retient ou écarte ces pages (profondeur, unicité, qualité perçue) et proposer des améliorations de contenu et de liens internes.

## Ce qui fonctionne

- Visibilité en hausse : 190 impressions sur les 14 derniers jours contre 136 avant.
- 7 pages principales indexées : `/`, `/archives.html`, `/guide-pedagogique.html`, `/le-projet.html`, `/sources.html`, `/glossaire.html`.
- 23 éditions indexées par Google.
- Plan du site `/sitemap.xml` lu par Google sans erreur (271 adresses envoyées).
- Plan du site `/sitemap-news.xml` lu par Google sans erreur (4 adresses envoyées).
- Balises des 133 éditions en français conformes : titres sans coupure, descriptions de 100 à 160 caractères, un seul titre principal, canonique présente, toutes dans le plan du site.
- Balises des 95 éditions en anglais conformes : titres sans coupure, descriptions de 100 à 160 caractères, un seul titre principal, canonique présente, toutes dans le plan du site.

## Ce qui ne fonctionne pas

- Presque aucune visite venue de Google : 8 clics en 28 jours.
- Découverte trop lente : 1 édition publiée depuis plus d’une semaine n’est pas connue de Google.

## Ce que seul le propriétaire peut faire

- Dans Search Console, collez l'adresse de l'édition du jour dans la barre du haut, puis « Demander une indexation » (quota limité par jour) ; répétez pour les éditions inconnues les plus récentes.
- Relisez les recommandations des agents avant de valider tout changement de titres ou de contenu.

## Conclusions des agents — 23 novembre 2026 : éditions françaises enfin explorées ; baisse des impressions due à la panne de traduction

**Verdict** : Les 12 éditions françaises du 4 au 15 novembre sont maintenant indexées : le blocage signalé le 16 novembre est levé. Le creux d'impressions du 11 au 16 novembre coïncide avec la panne de la traduction anglaise ; depuis le 17, le niveau est remonté. Le faible taux de clic (6 clics, 410 impressions) repose sur trop peu de données pour justifier de réécrire des titres. Une seule description anglaise hors norme a été trouvée et corrigée (16 novembre).
**Agents** : g, s, c, -, e, x, p, e, r, t, ,,  , s, e, o, -, c, o, n, t, e, n, t.

- [Écarté] **Éditions françaises du 4 au 15 novembre indexées** (mesuré (cause non prouvée)) — Google les a explorées le 16 novembre au soir, probablement après des demandes d'indexation. **Action** : Rien à faire côté site. Il reste inconnu pour les éditions du 27 octobre au 2 novembre (hors de l'échantillon inspecté).
- [Écarté] **Baisse des impressions (168 contre 242)** (moyenne) — Creux de 3 à 9 impressions par jour du 11 au 16 novembre, pendant la panne de traduction anglaise ; 19 à 27 par jour du 17 au 20. **Action** : Revérifier le 30 novembre.
- [Corrigé] **Description anglaise de 67 caractères (édition du 16 novembre)** (certain (page mesurée)) — Édition traduite avant le correctif de la PR 492 : la question seule servait de description. **Action** : Complément de 57 caractères ajouté (124 au total) dans description, og, twitter et données structurées ; texte visible inchangé, vérifié ligne à ligne.
- [Vous] **Titre et description de l'accueil peu incitatifs (23 impressions, 0 clic, position 3,9)** (faible (volume trop bas)) — Le titre décrit le format sans dire ce que le lecteur y trouve. **Action** : Non modifié : trop peu de données, et la mesure des titres réécrits en octobre serait brouillée. Pistes de l'agent : « Comprendre l'actualité en 3 scénarios chiffrés — Scénario » ; description commençant par « Que peut-il se passer ensuite ? ».
- [Écarté] **Pages anglaises sans clic (13, 24, 26 septembre, 17 octobre)** (faible (12 à 25 impressions)) — Volume insuffisant ; éditions figées. **Action** : Rien. À revoir si une page dépasse environ 100 impressions sans clic.
- [À faire] **Liens vers /index.html dans les gabarits hebdo et suivi** (certain) — Origine du gabarit hebdomadaire toujours inconnue ; impact faible. **Action** : Confier à seo-technical la recherche de l'origine, pour les pages à venir seulement.
- [À faire] **Descriptions françaises du 20 au 22 novembre limitées à la question** (moyenne) — Le générateur n'ajoute un complément qu'en dessous de 100 caractères. **Action** : Amélioration de second ordre dans generate_seo_head.py, pour les éditions futures ; non faite ce jour.
- [Vous] **Données structurées en français sur 10 pages anglaises de septembre ; hreflang manquant (13 et 24 septembre)** (certain) — Éditions figées, hors de l'exception autorisée. **Action** : À décider avec les liens de langue de septembre déjà signalés.

À faire par le propriétaire :
- Dans Search Console, confirmer si vous avez demandé l'indexation le 16 novembre ; la poursuivre pour les éditions du 27 octobre au 2 novembre et pour l'édition du jour.
- Décider du rattrapage des éditions anglaises du 11 au 15 novembre et des liens de langue manquants sur les éditions de septembre.
- Décider si le titre et la description de l'accueil doivent être réécrits maintenant ou après quatre semaines de mesure.

Ce que l'on ne sait pas encore :
- État d'indexation des éditions du 27 octobre au 2 novembre.
- Effet réel des titres réécrits en octobre.
- Quelle description anglaise le rapport automatique signalait exactement (celle du 16 novembre est la seule trouvée hors norme).

Prochain contrôle : 2026-11-30.

## Conclusions des agents — 16 novembre 2026 : traduction anglaise en panne depuis le 11 novembre ; français toujours peu exploré

**Verdict** : Les éditions françaises de plus de 7 jours restent inconnues de Google (12 sur 33 pages inspectées), alors que les éditions anglaises sont indexées le jour même : le maillage, le plan du site et les balises sont pourtant identiques, donc attendre ne suffit plus. Une panne du site a de plus été trouvée et corrigée : la traduction anglaise échouait chaque jour depuis le 11 novembre.
**Agents** : g, s, c, -, e, x, p, e, r, t, ,,  , s, e, o, -, t, e, c, h, n, i, c, a, l, ,,  , s, e, o, -, c, o, n, t, e, n, t, ..

- [Corrigé] **Traduction anglaise en échec du 11 au 16 novembre (6 éditions anglaises manquantes)** (certain (journal du workflow lu, correctif testé)) — Les liens de langue (hreflang) ajoutés au bloc /en/ du plan du site se trouvaient entre <loc> et <lastmod> ; le script de traduction ne retrouvait plus ce bloc et s'arrêtait avant d'enregistrer. Conséquences : plus de page anglaise, liens de langue des éditions françaises du 11 au 16 novembre vers des pages absentes, bouton EN renvoyant à l'accueil anglais. **Action** : Fait (PR 491) : l'expression tolère ces liens, test ajouté, traduction relancée pour l'édition du jour. Les éditions anglaises du 11 au 15 novembre ne sont pas rattrapées : voir « à décider ».
- [Corrigé] **Six descriptions de moins de 100 caractères (1 FR, 5 EN)** (certain (code lu, pages mesurées)) — La question seule servait de description ; la traduction anglaise, plus courte, tombait sous 100 caractères sans contrôle. **Action** : Fait (PR 492) : les deux générateurs complètent une description trop courte ; les 6 pages corrigées (description, og, twitter, données structurées ; texte visible inchangé, vérifié ligne à ligne).
- [Vous] **Éditions françaises inconnues de Google (12 de plus de 7 jours : du 27 octobre au 8 novembre sauf le 3)** (mesuré ; cause probable, non prouvée) — Rien ne bloque côté site (robots, canoniques, plan du site lu sans erreur, liens à un clic de l'accueil). Google semble explorer l'anglais en priorité. /archives.html n'a pas été relue depuis le 21 octobre. **Action** : Seul le propriétaire peut agir : demandes d'indexation, lecture de « Page de provenance » dans Search Console, liens venant d'autres sites.
- [À faire] **/guide-pedagogique.html « détectée, non indexée »** (moyenne) — Contenu qui recoupe fortement le-projet.html, exemple fictif, aucun lien depuis archives.html, titre peu parlant. **Action** : Page vivante, modifiable : exemple réel (budget 2027), liste d'éditions pour la classe, titre « Lire une probabilité et un scénario : guide pour la classe ». Non fait ce jour (réécriture de contenu : à valider).
- [Vous] **Liens de langue incomplets sur 12 éditions de septembre (13 au 24)** (certain (relu par l'agent)) — 12 éditions anglaises n'ont pas la balise hreflang vers elles-mêmes ; l'édition française du 13 septembre ne déclare pas sa version anglaise. Le plan du site est complet. **Action** : Éditions figées : ces balises sortent de l'exception autorisée. À décider par le propriétaire.
- [À faire] **Liens vers /index.html dans les gabarits hebdo et suivi** (certain) — hebdo/*.html et suivi/_gabarit.html pointent encore vers ../index.html ; la canonique de l'accueil est correcte, donc impact faible. **Action** : Non fait ce jour (origine du gabarit hebdomadaire à confirmer).
- [Écarté] **Titres des trois pages anglaises sans clic (13 et 24 septembre, 17 octobre)** (faible (72 impressions)) — Trop peu de données pour conclure ; la première est déjà réécrite le 12 octobre. **Action** : Rien à changer maintenant ; propositions de l'agent conservées pour un prochain contrôle.

À faire par le propriétaire :
- Dans Search Console, demander l'indexation de /archives.html (non relue depuis le 21 octobre), puis de quelques éditions françaises récentes par jour (en commençant par le 8 novembre), puis de /guide-pedagogique.html.
- Inspecter /en/archives/2026-11-10.html et lire « Pages de provenance » : cela dira comment Google découvre l'anglais et pas le français.
- Décider du rattrapage des éditions anglaises du 11 au 15 novembre (nouvelles pages ; liens de langue à ajouter sur les éditions françaises correspondantes).
- Décider d'ajouter les liens de langue manquants sur les éditions de septembre (13 au 24).
- Partager publiquement des éditions françaises : quelques liens extérieurs pèsent plus que tout réglage.

Ce que l'on ne sait pas encore :
- Pourquoi Google découvre l'anglais en quelques heures et le français non.
- Si les demandes d'indexation recommandées en octobre ont été faites.
- L'effet des titres réécrits le 12 octobre : 4 clics sur 426 impressions, trop peu pour conclure.

Prochain contrôle : 2026-11-23.

## Conclusions des agents — 16 octobre 2026 : titres coupés sur les éditions du 13 au 16 octobre

**Verdict** : Le problème « éditions inconnues de Google » est le même que celui conclu le 11 octobre : aucun blocage technique, Google explore rarement ce jeune site, et les correctifs de maillage sont déjà en place. Aucun nouvel audit n'a été lancé, les données n'ayant pas changé de nature ; il faut attendre le contrôle du 25 octobre. En revanche, une vraie cause nouvelle a été trouvée et corrigée : le générateur coupait les titres des éditions récentes en plein milieu d'une phrase.
**Agents** : gsc-expert (lecture des conclusions et du rapport, sans nouvel appel).

- [Corrigé] **Titres coupés par « … » sur 6 pages (éditions du 13 au 16 octobre, 4 en français, 2 en anglais)** (certain (code lu, pages relues)) — generate_seo_head.py coupait le titre proposé (presque toujours plus long que 59 caractères) alors que le h1 de l'édition est déjà un titre court et complet. Résultat : « …ou cette peur… », « …peut-il tenir sans… ». **Action** : Fait : le générateur prend désormais le h1 entier quand le titre proposé est trop long (avec la marque jusqu'à 59 caractères, sans la marque jusqu'à 70), et ne coupe qu'en dernier recours. 2 tests ajoutés. Titres, og:title et twitter:title corrigés sur les 6 pages (seules ces balises ont changé, vérifié ligne à ligne). Les titres anglais viennent de la traduction du titre français, donc les prochains seront corrects.
- [Corrigé] **Description anglaise trop courte (édition du 12 octobre, 84 caractères)** (certain) — La description était la question traduite, sans le complément habituel. **Action** : Fait : complément ajouté (146 caractères) dans description, og et twitter uniquement. Toutes les éditions en français et en anglais sont maintenant dans la norme (titre sans coupure, description de 100 à 160 caractères).
- [Corrigé] **Pages anglaises déclarées en français** (certain) — La balise « language » restait à fr-FR sur les pages anglaises (la langue du document et le JSON-LD étaient déjà en anglais). **Action** : Fait : translate_daily.py la passe à en-US pour les prochaines éditions, et l'édition anglaise du jour est corrigée. Les anciennes éditions anglaises, figées, ne sont pas touchées (impact faible).
- [Vous] **10 éditions de plus de 7 jours inconnues de Google** (mesuré, cause déjà établie le 11 octobre) — Exploration rare d'un site jeune et peu cité ; correctifs de maillage déjà faits (bloc « Les éditions du mois », liens précédente/suivante). Aucun nouvel élément depuis le 11 octobre. **Action** : Rien de nouveau à corriger dans le site. Les demandes d'indexation dans Search Console restent à faire par vous (voir ci-dessous).

À faire par le propriétaire :
- Dans Search Console, demander l'indexation de /archives.html en priorité, puis de l'édition du jour et d'une dizaine d'éditions récentes par jour.
- Demander aussi l'indexation de /guide-pedagogique.html, seule page principale encore « détectée, non indexée ».

Ce que l'on ne sait pas encore :
- Si les titres complets font monter le taux de clic : trop peu de données (299 impressions sur 28 jours) pour conclure avant plusieurs semaines.
- Les liens « édition précédente » des pages déjà publiées affichent encore l'ancien titre coupé (pages figées, non modifiées).

Prochain contrôle : 2026-10-25.

## Requêtes principales

- « lilia hassaine ia » : 2 clic(s), 4 impression(s), position 14,2
- « les scénarios » : 0 clic(s), 11 impression(s), position 20,7
- « viralité organique dirigée » : 0 clic(s), 9 impression(s), position 9,8
- « eu new solvency requirements 2025 » : 0 clic(s), 8 impression(s), position 78,6
- « scénarios email » : 0 clic(s), 7 impression(s), position 82,6
- « lilia hassaine pangram » : 0 clic(s), 4 impression(s), position 8,5
- « fair sports » : 0 clic(s), 3 impression(s), position 35,3
- « how do healthcare deserts affect access to medical care? in 2026 » : 0 clic(s), 2 impression(s), position 6

## Pages les plus vues

- `/le-projet.html` : 38 impressions, 0 clic(s), position 11,4
- `/en/archives/2026-10-17.html` : 23 impressions, 0 clic(s), position 5,1
- `/en/archives/2026-10-07.html` : 19 impressions, 1 clic(s), position 3,8
- `/` : 19 impressions, 0 clic(s), position 3,9
- `/archives/2026-11-14.html` : 18 impressions, 1 clic(s), position 7
- `/en/archives/2026-11-21.html` : 17 impressions, 2 clic(s), position 5,4
- `/archives/2026-11-13.html` : 10 impressions, 1 clic(s), position 6,3
- `/archives/2026-10-03.html` : 10 impressions, 0 clic(s), position 9,7

## Indexation page par page

- `/` : ok
- `/archives.html` : ok
- `/guide-pedagogique.html` : ok
- `/le-projet.html` : ok
- `/sources.html` : ok
- `/glossaire.html` : ok
- `/en/` : ok
- `/archives/2026-12-03.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 0 j
- `/archives/2026-12-02.html` : ok, publiée il y a 1 j
- `/archives/2026-12-01.html` : ok, publiée il y a 2 j
- `/archives/2026-11-30.html` : ok, publiée il y a 3 j
- `/archives/2026-11-29.html` : ok, publiée il y a 4 j
- `/archives/2026-11-28.html` : ok, publiée il y a 5 j
- `/archives/2026-11-27.html` : ok, publiée il y a 6 j
- `/archives/2026-11-26.html` : ok, publiée il y a 7 j
- `/archives/2026-11-25.html` : ok, publiée il y a 8 j
- `/archives/2026-11-24.html` : ok, publiée il y a 9 j
- `/archives/2026-11-23.html` : ok, publiée il y a 10 j
- `/archives/2026-11-22.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 11 j
- `/archives/2026-11-21.html` : ok, publiée il y a 12 j
- `/archives/2026-11-20.html` : ok, publiée il y a 13 j
- `/archives/2026-11-19.html` : ok, publiée il y a 14 j
- `/archives/2026-11-18.html` : ok, publiée il y a 15 j
- `/archives/2026-11-17.html` : ok, publiée il y a 16 j
- `/archives/2026-11-16.html` : ok, publiée il y a 17 j
- `/archives/2026-11-15.html` : ok, publiée il y a 18 j
- `/archives/2026-11-14.html` : ok, publiée il y a 19 j
- `/en/archives/2026-12-03.html` : decouverte (Détectée, actuellement non indexée), publiée il y a 0 j
- `/en/archives/2026-12-02.html` : ok, publiée il y a 1 j
- `/en/archives/2026-12-01.html` : ok, publiée il y a 2 j
- `/en/archives/2026-11-30.html` : ok, publiée il y a 3 j
- `/en/archives/2026-11-29.html` : ok, publiée il y a 4 j
- `/en/archives/2026-11-28.html` : ok, publiée il y a 5 j

Le compteur « indexées » des plans du site n'est pas fiable : l'inspection page par page fait foi.
