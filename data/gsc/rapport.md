# Rapport Search Console

Site `sc-domain:lesscenarios.fr` · données Google du 2026-11-28 au 2026-12-25 · synchronisé le 2026-12-28 (les chiffres de Google ont ~3 jours de retard).

**Verdict : CRITIQUE** — 4 éditions de plus de 7 jours sont inconnues de Google (sur 49 pages inspectées). Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours.

## Chiffres (28 jours)

- 1 clics, 304 impressions, taux de clic 0,3 %, position moyenne 15,5.
- Pages indexées : 39 sur 49 inspectées ; éditions inconnues de Google : 8 (dont 4 de plus de 7 jours).
- Requêtes : 24 (dont 7 avec le nom du site).
- Tendance (14 jours, jusqu'au 2026-12-25) : impressions 176 contre 128, clics 1 contre 0.

## À résoudre — critique

- 4 éditions de plus de 7 jours sont inconnues de Google (sur 49 pages inspectées). **Action** : Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours. **Agent à envoyer** : seo-technical + seo-sitemap. **Mission** : Diagnostiquer pourquoi ces éditions restent inconnues de Google : profondeur de clics depuis l'accueil, liens internes vers les éditions récentes, structure et dates du plan du site, robots.txt, vitesse. Rendre un plan correctif chiffré, classé par impact.

## À résoudre — important

- 2 pages : Google a lu la page et a décidé de ne pas l'indexer (qualité ou doublon perçu) (`/dossiers/energie-et-nucleaire.html`, `/dossiers/musique.html`). **Action** : Apporter de la valeur propre (analyse, chiffres, sources) et vérifier les doublons. **Agent à envoyer** : seo-content. **Mission** : Comprendre pourquoi Google retient ou écarte ces pages (profondeur, unicité, qualité perçue) et proposer des améliorations de contenu et de liens internes.
- Éditions en français : 3 titres trop longs. **Action** : Corriger via les générateurs (voir .claude/seo-routage.md). **Mission** : Correction directe dans les générateurs (generate_seo_head.py), puis régénération et tests.

## À surveiller

- Pages en première page de Google sans aucun clic : `/archives/2026-09-10.html`. **Action** : Titre ou description à rendre plus incitatif. **Agent à envoyer** : seo-content. **Mission** : Réécrire titre et description de ces pages (liste dans le rapport), puis vérifier la cohérence avec le contenu.

## Ce qui fonctionne

- Visibilité en hausse : 176 impressions sur les 14 derniers jours contre 128 avant.
- 27 pages principales indexées : `/`, `/archives.html`, `/actualite.html`, `/guide-pedagogique.html`, `/le-projet.html`, `/sources.html`.
- 12 éditions indexées par Google.
- Plan du site `/sitemap.xml` lu par Google sans erreur (233 adresses envoyées).
- Plan du site `/sitemap-news.xml` lu par Google sans erreur (4 adresses envoyées).

## Ce qui ne fonctionne pas

- Presque aucune visite venue de Google : 1 clic en 28 jours.
- Découverte trop lente : 4 éditions publiées depuis plus d’une semaine ne sont pas connues de Google.
- Pages principales non indexées : `/dossiers/energie-et-nucleaire.html`, `/dossiers/musique.html`.

## Ce que seul le propriétaire peut faire

- Dans Search Console, collez l'adresse de l'édition du jour dans la barre du haut, puis « Demander une indexation » (quota limité par jour) ; répétez pour les éditions inconnues les plus récentes.
- Faites de même pour les pages principales « détectées, non indexées » (guide pédagogique, par exemple).
- Relisez les recommandations des agents avant de valider tout changement de titres ou de contenu.

## Conclusions des agents — 21 décembre 2026 : éditions des 8 au 12 décembre inconnues de Google ; aucun défaut du site trouvé

**Verdict** : Rapport critique, mais aucun défaut technique : les éditions des 8 au 12 sont identiques à leurs voisines indexées (canonique, robots, plan du site, liens à un clic depuis l'accueil et Éditions). Google a presque cessé de revenir sur le site depuis le 8 décembre (accueil lu le 11, Éditions le 9) ; les éditions des 13 à 15 semblent indexées grâce à des demandes manuelles. Les éditions du 16 au 20 ont moins de 7 jours selon le retard de Google. Aucune correction de code n'a été jugée utile.
**Agents** : gsc-expert, seo-technical, seo-sitemap.

- [Vous] **Éditions du 8 au 12 décembre inconnues de Google** (mesuré (cause probable, non prouvée)) — Fréquence d'exploration très faible : aucun passage de Google sur ces pages ; le site n'a pas de défaut visible. **Action** : Demander l'indexation dans Search Console ; consulter les statistiques d'exploration.
- [Vous] **Liens des éditions récentes peu visibles sur l'accueil** (certain (code lu)) — Seules 4 éditions sont affichées en clair ; les autres sont dans un bloc replié (liens présents dans le HTML). **Action** : Étendre à 7 éditions : effet jugé faible, changement visuel à décider.
- [Vous] **Plan du site : lastmod trop souvent mis à jour, changefreq et priority inutiles** (moyenne (générateur non relu en entier)) — update_sitemap_xml ne met pas à jour sources.html ni les thèmes ; 19 adresses portent la date du jour. **Action** : Non modifié (doute, gain modeste) : à décider.
- [Vous] **Fuseau des éditions (+02:00 en hiver, minuit)** (moyenne) — Décalage probablement figé dans generate_seo_head.py ; éditions passées figées. **Action** : À vérifier pour les futures éditions seulement.

À faire par le propriétaire :
- Dans Search Console, demander l'indexation de /archives.html, puis des éditions des 12, 11, 10, 9 et 8 décembre, puis de l'édition du jour (quota quotidien).
- Ouvrir Paramètres, puis Statistiques sur l'exploration : relever le nombre de requêtes par jour et l'état de l'hôte depuis le 1er décembre.
- Confirmer si vous avez demandé l'indexation des 13, 14 et 15 décembre le 15.
- Décider : règle des titres (édition du 8 décembre), menu du bas vers « / », nettoyage du plan du site, 7 éditions visibles sur l'accueil.

Ce que l'on ne sait pas encore :
- Cause de l'arrêt de l'exploration vers le 8 décembre (statistiques d'exploration non accessibles par l'API).
- État des éditions antérieures au 1er décembre.

Prochain contrôle : 2026-12-28.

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

## Requêtes principales

- « les scénarios » : 0 clic(s), 6 impression(s), position 30,8
- « scenarii » : 0 clic(s), 6 impression(s), position 94,8
- « scénarios » : 0 clic(s), 6 impression(s), position 38,2
- « percées ia ml cette semaine » : 0 clic(s), 5 impression(s), position 9
- « des scénarios » : 0 clic(s), 4 impression(s), position 31,8
- « scenqrio » : 0 clic(s), 3 impression(s), position 90
- « 3 scenarios » : 0 clic(s), 2 impression(s), position 5
- « droite et centre 2027 » : 0 clic(s), 2 impression(s), position 87

## Pages les plus vues

- `/le-projet.html` : 39 impressions, 0 clic(s), position 19,9
- `/en/archives/2026-08-30.html` : 17 impressions, 0 clic(s), position 8,9
- `/en/archives/2026-08-08.html` : 16 impressions, 0 clic(s), position 6,6
- `/` : 14 impressions, 0 clic(s), position 63,8
- `/archives/2026-09-10.html` : 11 impressions, 0 clic(s), position 6,4
- `/en/archives/2026-09-15.html` : 9 impressions, 0 clic(s), position 9,8
- `/en/archives/2026-09-24.html` : 9 impressions, 0 clic(s), position 3,4
- `/archives/2026-11-14.html` : 8 impressions, 0 clic(s), position 9,4

## Indexation page par page

- `/` : ok
- `/archives.html` : ok
- `/actualite.html` : ok
- `/guide-pedagogique.html` : ok
- `/le-projet.html` : ok
- `/sources.html` : ok
- `/glossaire.html` : ok
- `/archives/2026-12-27.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 1 j
- `/archives/2026-12-26.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 2 j
- `/archives/2026-12-25.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 3 j
- `/archives/2026-12-24.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 4 j
- `/archives/2026-12-23.html` : ok, publiée il y a 5 j
- `/archives/2026-12-22.html` : ok, publiée il y a 6 j
- `/archives/2026-12-21.html` : ok, publiée il y a 7 j
- `/archives/2026-12-20.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 8 j
- `/archives/2026-12-19.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 9 j
- `/archives/2026-12-18.html` : ok, publiée il y a 10 j
- `/archives/2026-12-17.html` : ok, publiée il y a 11 j
- `/archives/2026-12-16.html` : ok, publiée il y a 12 j
- `/archives/2026-12-15.html` : ok, publiée il y a 13 j
- `/archives/2026-12-14.html` : ok, publiée il y a 14 j
- `/archives/2026-12-13.html` : ok, publiée il y a 15 j
- `/archives/2026-12-12.html` : ok, publiée il y a 16 j
- `/archives/2026-12-11.html` : ok, publiée il y a 17 j
- `/archives/2026-12-10.html` : ok, publiée il y a 18 j
- `/archives/2026-12-09.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 19 j
- `/archives/2026-12-08.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 20 j
- `/dossiers/asie.html` : ok
- `/dossiers/autres-sports.html` : ok
- `/dossiers/budget-de-la-france.html` : ok
- `/dossiers/cinema-et-series.html` : ok
- `/dossiers/climat-et-meteo.html` : ok
- `/dossiers/cybersecurite.html` : ok
- `/dossiers/energie-et-nucleaire.html` : exploree (Explorée, actuellement non indexée)
- `/dossiers/epidemie-ebola-en-rdc.html` : ok
- `/dossiers/espace-et-astronomie.html` : ok
- `/dossiers/extreme-droite-en-europe.html` : ok
- `/dossiers/football.html` : ok
- `/dossiers/intelligence-artificielle.html` : ok
- `/dossiers/jeux-video.html` : ok
- `/dossiers/livres-et-theatre.html` : ok
- `/dossiers/mouvement-lyceen.html` : ok
- `/dossiers/musique.html` : exploree (Explorée, actuellement non indexée)
- `/dossiers/presidentielle-2027.html` : ok
- `/dossiers/proche-orient.html` : ok
- `/dossiers/reseaux-sociaux.html` : ok
- `/dossiers/television.html` : ok
- `/dossiers/trump-et-etats-unis.html` : ok
- `/dossiers/ukraine-et-russie.html` : ok

Le compteur « indexées » des plans du site n'est pas fiable : l'inspection page par page fait foi.
