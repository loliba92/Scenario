# Rapport Search Console

Site `sc-domain:lesscenarios.fr` · données Google du 2026-11-20 au 2026-12-17 · synchronisé le 2026-12-20 (les chiffres de Google ont ~3 jours de retard).

**Verdict : CRITIQUE** — 5 éditions de plus de 7 jours sont inconnues de Google (sur 27 pages inspectées). Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours.

## Chiffres (28 jours)

- 3 clics, 260 impressions, taux de clic 1,1 %, position moyenne 19,2.
- Pages indexées : 17 sur 27 inspectées ; éditions inconnues de Google : 10 (dont 5 de plus de 7 jours).
- Requêtes : 19 (dont 5 avec le nom du site).
- Tendance (14 jours, jusqu'au 2026-12-17) : impressions 109 contre 151, clics 1 contre 2.

## À résoudre — critique

- 5 éditions de plus de 7 jours sont inconnues de Google (sur 27 pages inspectées). **Action** : Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours. **Agent à envoyer** : seo-technical + seo-sitemap. **Mission** : Diagnostiquer pourquoi ces éditions restent inconnues de Google : profondeur de clics depuis l'accueil, liens internes vers les éditions récentes, structure et dates du plan du site, robots.txt, vitesse. Rendre un plan correctif chiffré, classé par impact.

## À résoudre — important

- Éditions en français : 2 titres trop longs. **Action** : Corriger via les générateurs (voir .claude/seo-routage.md). **Mission** : Correction directe dans les générateurs (generate_seo_head.py), puis régénération et tests.

## À surveiller

- Seulement 19 requêtes enregistrées. **Action** : Trop peu pour piloter par mots-clés : viser d'abord l'indexation des éditions. **Agent à envoyer** : seo-cluster. **Mission** : Proposer des axes thématiques (matières, sujets récurrents) et un maillage interne pour élargir les requêtes, sans produire de pages en série.
- Pages en première page de Google sans aucun clic : `/archives/2026-09-10.html`, `/archives/2026-11-14.html`. **Action** : Titre ou description à rendre plus incitatif. **Agent à envoyer** : seo-content. **Mission** : Réécrire titre et description de ces pages (liste dans le rapport), puis vérifier la cohérence avec le contenu.

## Ce qui fonctionne

- 7 pages principales indexées : `/`, `/archives.html`, `/actualite.html`, `/guide-pedagogique.html`, `/le-projet.html`, `/sources.html`.
- 10 éditions indexées par Google.
- Plan du site `/sitemap.xml` lu par Google sans erreur (214 adresses envoyées).
- Plan du site `/sitemap-news.xml` lu par Google sans erreur (2 adresses envoyées).

## Ce qui ne fonctionne pas

- Presque aucune visite venue de Google : 3 clics en 28 jours.
- Découverte trop lente : 5 éditions publiées depuis plus d’une semaine ne sont pas connues de Google.

## Ce que seul le propriétaire peut faire

- Dans Search Console, collez l'adresse de l'édition du jour dans la barre du haut, puis « Demander une indexation » (quota limité par jour) ; répétez pour les éditions inconnues les plus récentes.
- Relisez les recommandations des agents avant de valider tout changement de titres ou de contenu.

## Conclusions des agents — 14 décembre 2026 : pas de blocage ; version anglaise retirée, liens vers /index.html d'origine trouvée

**Verdict** : Aucun problème critique. Les pages anglaises du rapport n'existent plus (version anglaise retirée en décembre) : elles expliquent une part des impressions en baisse. L'adresse /index.html est découverte par des liens internes : l'origine est trouvée (gabarits hebdo et suivi, et le menu du bas assets/bottom-nav.js) ; les gabarits sont corrigés. Le titre de 87 caractères de l'édition du 8 décembre vient d'une règle du générateur qui garde en entier les titres de 60 à 90 caractères ; la règle est à arbitrer par le propriétaire.
**Agents** : gsc-expert, seo-technical, seo-content.

- [Corrigé] **Pages anglaises du rapport supprimées** (certain (documentation du dépôt)) — La version anglaise a été retirée ; le rapport comptait encore ses adresses. Une relecture des éditions françaises de mêmes dates par seo-content a été écartée (mauvaises pages). **Action** : Le rapport ignore désormais les adresses /en/ dans « sans clic » (gsc_report.py).
- [Corrigé] **Liens vers /index.html** (certain (code lu)) — hebdo et suivi recopient un gabarit avec ../index.html ; assets/bottom-nav.js (199 pages) pointe aussi vers index.html. **Action** : Gabarit suivi et générateur hebdo corrigés (« / »). bottom-nav.js non modifié : fichier partagé, comportement de l'application installée et onglet anglais à décider.
- [Vous] **Titre de 87 caractères (édition du 8 décembre)** (certain (mesuré)) — titre_depuis_h1 garde entier un h1 de 71 à 90 caractères, sans la marque ; le rapport signale au-delà de 82. **Action** : Non modifié : choix de règle à faire par le propriétaire (titre court rédigé à part ou titre long). Proposition pour le 8 décembre : « Ukraine-Russie : un accord de paix à Abou Dhabi ? — Scénario ».
- [Corrigé] **Légende « Agents » illisible dans le rapport** (certain) — Chaîne traitée comme une liste. **Action** : Corrigé dans gsc_report.py.

À faire par le propriétaire :
- Dans Search Console, demander l'indexation de /archives.html puis de l'édition du jour ; inspecter /archives/2026-11-22.html.
- Décider de la règle des titres (59 caractères avec la marque, ou titres longs) et du titre de l'édition du 8 décembre.
- Décider si le menu du bas (bottom-nav.js) doit pointer vers « / » ; confirmer que les récapitulatifs hebdomadaires du 22 novembre au 6 décembre manquants étaient voulus.

Ce que l'on ne sait pas encore :
- Date exacte du retrait de l'anglais et part de la baisse qui lui revient.
- État d'indexation de l'édition du 22 novembre (hors échantillon).

Prochain contrôle : 2026-12-21.

## Conclusions des agents — 7 décembre 2026 : une seule édition ancienne inconnue de Google (22 novembre), sans blocage technique

**Verdict** : L'édition du 22 novembre (15 jours) n'a jamais été traitée par Google, alors que ses voisines des 21 et 23 sont indexées. Rien ne l'explique côté site : même gabarit, canonique correcte, présente dans le plan du site, à un clic de l'accueil et de la page Éditions, aucune consigne de blocage. La cause la plus probable est la rareté des explorations d'un site jeune. Aucune correction n'est justifiée ; seule une demande d'indexation dans Search Console peut débloquer la situation.
**Agents** : gsc-expert, seo-technical, seo-sitemap.

- [Vous] **Édition du 22 novembre inconnue de Google (« Google ne reconnaît pas cette URL »)** (mesuré ; cause probable, non prouvée) — Aucun défaut relevé : balises, canonique, plan du site, liens internes et poids identiques aux éditions voisines indexées. Exploration rare d'un site jeune et peu cité. **Action** : Demande d'indexation dans Search Console (édition figée, rien à modifier sur la page).
- [Écarté] **Édition du 5 décembre inconnue de Google** (mesuré) — Publiée il y a deux jours : délai normal. **Action** : Rien ; à revérifier au prochain contrôle.
- [Écarté] **Plan du site : « 0 page indexée » dans le champ de l'API** (faible) — Ce champ ne correspond pas aux 24 éditions que l'inspection d'adresses donne comme indexées ; les plans sont lus sans erreur (279 et 4 adresses). **Action** : Se fier à l'inspection d'adresses, pas à ce compteur.
- [À faire] **Dates lastmod et lignes changefreq/priority du plan du site** (moyenne) — Quelques dates anglaises ou de pages vivantes ne suivent pas la vraie modification ; changefreq et priority sont ignorés par Google. **Action** : Non modifié : gain nul pour l'indexation, risque de brouiller le plan que Google lit sans erreur. À décider avec le propriétaire.
- [À faire] **Liens vers /index.html dans les gabarits hebdo et suivi** (certain) — Déjà signalé le 16 novembre ; l'accueil n'en contient aucun et sa canonique est correcte. **Action** : Impact faible, pages à venir seulement ; non traité ce jour.
- [Vous] **Liens « Sources » en redirection temporaire (Google) sur les éditions des 12, 22 et 25 novembre** (certain (pages relues)) — Adresses de redirection du moteur de recherche recopiées au lieu de l'adresse réelle ; les éditions du 1er au 6 décembre n'en contiennent plus. **Action** : Éditions figées : non modifiées. Sans lien avec l'absence d'indexation.
- [Vous] **Aucun récapitulatif hebdomadaire depuis le 15 novembre** (mesuré (cause inconnue)) — Dernier fichier hebdo/2026-11-15.html ; arrêt voulu ou panne du workflow hebdo.yml, non vérifié. **Action** : À confirmer par le propriétaire avant toute relance.
- [Vous] **/archives.html non relue par Google depuis le 17 novembre** (mesuré) — Google n'a pas vu le lien vers l'édition du 22 novembre placé sur cette page. **Action** : Demander l'indexation de /archives.html en premier.

À faire par le propriétaire :
- Dans Search Console, demander l'indexation de /archives.html, puis de /archives/2026-11-22.html, puis de l'édition du jour.
- Dire si les récapitulatifs hebdomadaires sont arrêtés volontairement depuis le 15 novembre.
- Décider si le plan du site doit être allégé (changefreq, priority) et ses dates alignées.

Ce que l'on ne sait pas encore :
- Pourquoi Google a ignoré uniquement le 22 novembre parmi ses voisines.
- Effet du titre et de la description de l'accueil (décision du 23 novembre toujours ouverte).

Prochain contrôle : 2026-12-14.

## Conclusions des agents — 23 novembre 2026 : éditions françaises enfin explorées ; baisse des impressions due à la panne de traduction

**Verdict** : Les 12 éditions françaises du 4 au 15 novembre sont maintenant indexées : le blocage signalé le 16 novembre est levé. Le creux d'impressions du 11 au 16 novembre coïncide avec la panne de la traduction anglaise ; depuis le 17, le niveau est remonté. Le faible taux de clic (6 clics, 410 impressions) repose sur trop peu de données pour justifier de réécrire des titres. Une seule description anglaise hors norme a été trouvée et corrigée (16 novembre).
**Agents** : gsc-expert, seo-content.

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

## Requêtes principales

- « lilia hassaine ia » : 2 clic(s), 4 impression(s), position 14,2
- « eu new solvency requirements 2025 » : 0 clic(s), 8 impression(s), position 78,6
- « les scénarios » : 0 clic(s), 6 impression(s), position 35
- « scenarii » : 0 clic(s), 6 impression(s), position 94,8
- « lilia hassaine pangram » : 0 clic(s), 4 impression(s), position 8,5
- « scénarios email » : 0 clic(s), 4 impression(s), position 92,5
- « droite et centre 2027 » : 0 clic(s), 2 impression(s), position 87
- « scénarios » : 0 clic(s), 2 impression(s), position 63

## Pages les plus vues

- `/le-projet.html` : 28 impressions, 0 clic(s), position 20,7
- `/en/archives/2026-11-21.html` : 20 impressions, 2 clic(s), position 5
- `/` : 15 impressions, 0 clic(s), position 60
- `/en/archives/2026-11-05.html` : 12 impressions, 1 clic(s), position 55,4
- `/en/archives/2026-09-24.html` : 12 impressions, 0 clic(s), position 7,2
- `/archives/2026-11-14.html` : 11 impressions, 0 clic(s), position 7,2
- `/en/archives/2026-08-30.html` : 11 impressions, 0 clic(s), position 8,6
- `/en/archives/2026-10-17.html` : 11 impressions, 0 clic(s), position 4,4

## Indexation page par page

- `/` : ok
- `/archives.html` : ok
- `/actualite.html` : ok
- `/guide-pedagogique.html` : ok
- `/le-projet.html` : ok
- `/sources.html` : ok
- `/glossaire.html` : ok
- `/archives/2026-12-20.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 0 j
- `/archives/2026-12-19.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 1 j
- `/archives/2026-12-18.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 2 j
- `/archives/2026-12-17.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 3 j
- `/archives/2026-12-16.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 4 j
- `/archives/2026-12-15.html` : ok, publiée il y a 5 j
- `/archives/2026-12-14.html` : ok, publiée il y a 6 j
- `/archives/2026-12-13.html` : ok, publiée il y a 7 j
- `/archives/2026-12-12.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 8 j
- `/archives/2026-12-11.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 9 j
- `/archives/2026-12-10.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 10 j
- `/archives/2026-12-09.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 11 j
- `/archives/2026-12-08.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 12 j
- `/archives/2026-12-07.html` : ok, publiée il y a 13 j
- `/archives/2026-12-06.html` : ok, publiée il y a 14 j
- `/archives/2026-12-05.html` : ok, publiée il y a 15 j
- `/archives/2026-12-04.html` : ok, publiée il y a 16 j
- `/archives/2026-12-03.html` : ok, publiée il y a 17 j
- `/archives/2026-12-02.html` : ok, publiée il y a 18 j
- `/archives/2026-12-01.html` : ok, publiée il y a 19 j

Le compteur « indexées » des plans du site n'est pas fiable : l'inspection page par page fait foi.
