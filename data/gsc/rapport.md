# Rapport Search Console

Site `sc-domain:lesscenarios.fr` · données Google du 2026-12-03 au 2026-12-30 · synchronisé le 2027-01-02 (les chiffres de Google ont ~3 jours de retard).

**Verdict : CRITIQUE** — 2 éditions de plus de 7 jours sont inconnues de Google (sur 61 pages inspectées). Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours.

## Chiffres (28 jours)

- 2 clics, 285 impressions, taux de clic 0,7 %, position moyenne 16,3.
- Pages indexées : 55 sur 61 inspectées ; éditions inconnues de Google : 6 (dont 2 de plus de 7 jours).
- Requêtes : 24 (dont 8 avec le nom du site).
- Tendance (14 jours, jusqu'au 2026-12-30) : impressions 173 contre 112, clics 1 contre 1.

## À résoudre — critique

- 2 éditions de plus de 7 jours sont inconnues de Google (sur 61 pages inspectées). **Action** : Demander l'indexation dans Search Console, vérifier un lien interne depuis une page déjà indexée, patienter si la page a moins de 7 jours. **Agent à envoyer** : seo-technical + seo-sitemap. **Mission** : Diagnostiquer pourquoi ces éditions restent inconnues de Google : profondeur de clics depuis l'accueil, liens internes vers les éditions récentes, structure et dates du plan du site, robots.txt, vitesse. Rendre un plan correctif chiffré, classé par impact.

## À résoudre — important

- Éditions en français : 4 titres trop longs. **Action** : Corriger via les générateurs (voir .claude/seo-routage.md). **Mission** : Correction directe dans les générateurs (generate_seo_head.py), puis régénération et tests.

## À surveiller

- Pages en première page de Google sans aucun clic : `/archives/2026-09-10.html`. **Action** : Titre ou description à rendre plus incitatif. **Agent à envoyer** : seo-content. **Mission** : Réécrire titre et description de ces pages (liste dans le rapport), puis vérifier la cohérence avec le contenu.

## Ce qui fonctionne

- Visibilité en hausse : 173 impressions sur les 14 derniers jours contre 112 avant.
- 40 pages principales indexées : `/`, `/archives.html`, `/actualite.html`, `/climat.html`, `/guide-pedagogique.html`, `/le-projet.html`.
- 15 éditions indexées par Google.
- Plan du site `/sitemap.xml` lu par Google sans erreur (244 adresses envoyées).
- Plan du site `/sitemap-news.xml` lu par Google sans erreur (3 adresses envoyées).

## Ce qui ne fonctionne pas

- Presque aucune visite venue de Google : 2 clics en 28 jours.
- Découverte trop lente : 2 éditions publiées depuis plus d’une semaine ne sont pas connues de Google.

## Ce que seul le propriétaire peut faire

- Dans Search Console, collez l'adresse de l'édition du jour dans la barre du haut, puis « Demander une indexation » (quota limité par jour) ; répétez pour les éditions inconnues les plus récentes.
- Relisez les recommandations des agents avant de valider tout changement de titres ou de contenu.

## Conclusions des agents — 28 décembre 2026 : état de toutes les éditions ; parutions annoncées tout de suite à Google

**Verdict** : 158 éditions vérifiées une à une : 115 indexées, 25 lues mais non retenues, 18 inconnues de Google. Les décryptages récents sont trouvés en quelques heures, les éditions depuis le 24 décembre ne le sont pas encore.
**Agents** : aucun (mesure directe dans Search Console).

- [Corrigé] **Éditions du jour découvertes lentement** (mesuré (cause probable, non prouvée)) — Exploration rare ; pages d'édition bien plus lourdes que les décryptages (environ 160 Ko contre 18) ; plans du site redonnés à Google une seule fois par jour. **Action** : Pages allégées à environ 33 Ko ; plans du site redonnés après chaque parution (gsc_sync.py --annoncer).
- [Corrigé] **Heure de parution fausse en hiver** (certain) — Minuit à l'heure d'été était écrit dans la page : la veille au soir pour Google. **Action** : Heure réelle de Paris pour les prochaines éditions.
- [Vous] **Adresse des éditions sans mot du sujet** (certain (effet non mesuré)) — L'adresse ne contient que la date. **Action** : Décider si les prochaines adresses contiennent les mots du sujet.

À faire par le propriétaire :
- Demander l'indexation de l'accueil, de /archives.html, puis de l'édition du jour dans Search Console.

Ce que l'on ne sait pas encore :
- Si les décryptages indexés très vite l'ont été après une demande manuelle.

Prochain contrôle : 2027-01-04.

## Conclusions des agents — 28 décembre 2026 : exploration en reprise partielle ; dossiers mieux reliés entre eux, répétitions retirées

**Verdict** : Rapport critique par son seuil (4 éditions de plus de 7 jours inconnues), mais aucun défaut trouvé sur ces pages. L'exploration reprend en partie : 13 pages inspectées lues entre le 21 et le 24 décembre, éditions des 10, 11 et 12 désormais indexées. L'accueil, Éditions et L'actualité n'ont pas été relus depuis les 11, 9 et 7 décembre : Google n'a pas encore vu leur nouvelle présentation. Le point corrigé concerne les dossiers : 14 sur 22 n'étaient cités par aucun autre dossier, dont les deux que Google a écartés.
**Agents** : gsc-expert, seo-technical, seo-sitemap, seo-content.

- [Vous] **Éditions des 8, 9, 19 et 20 décembre inconnues de Google** (mesuré (cause probable, non prouvée)) — Exploration rare. Pages en ligne, présentes dans le plan du site, liées depuis l'accueil et Éditions, sans différence trouvée avec leurs voisines indexées. **Action** : Demander l'indexation dans Search Console.
- [À faire] **Dossiers « Énergie et nucléaire » et « Musique » lus mais non indexés** (mesuré (cause non prouvée)) — Google les a lus les 17 et 18 décembre, avec environ 6 actualités chacun ; ils en ont maintenant 15 et 16. Des dossiers aussi courts sont indexés : la longueur n'explique pas tout. **Action** : Pages améliorées (voir ci-dessous) ; demander l'indexation, puis vérifier au prochain contrôle.
- [Corrigé] **Quatorze dossiers cités par aucun autre dossier** (certain (mesuré)) — Le bas de page proposait toujours les huit dossiers les plus fournis. **Action** : dossiers.py : chaque dossier est maintenant cité par au moins quatre autres.
- [Corrigé] **Même nouvelle répétée le même jour dans un dossier** (certain (mesuré)) — Les fiches sorties de l'actualité échappaient à la recherche de doublons (mort de Frankie Valli racontée trois fois). **Action** : dossiers.py : 12 répétitions retirées ; bilans révisés et étapes d'un autre jour conservés.
- [Corrigé] **Descriptions des dossiers promettant des scénarios absents, ou trop longues** (certain (mesuré)) — Texte unique pour tous les dossiers, coupé parfois au milieu d'un mot. **Action** : 160 caractères au plus, sans mot coupé ; les scénarios ne sont annoncés que si une édition est liée.
- [Vous] **Trois titres de plus de 82 caractères (8, 15 et 24 décembre)** (certain (mesuré)) — Le générateur garde entiers les titres longs, par choix. **Action** : Non modifié : la règle attend votre décision depuis le 14 décembre. Des titres courts sont proposés dans le journal.
- [Vous] **Aucun lien de L'actualité vers les dossiers** (certain (code lu)) — Seule la page Météo mène aux 22 dossiers. **Action** : Ajouter une liste « Dossiers » au bas de L'actualité : changement visuel à décider.
- [Écarté] **Édition du 10 septembre vue 11 fois sans clic** (certain (calcul)) — Trop peu d'affichages pour conclure. **Action** : Rien.
- [Corrigé] **Page Météo absente du suivi Search Console** (certain (code lu)) — Elle ne figurait pas dans la liste des pages inspectées. **Action** : Ajoutée dans gsc_sync.py.

À faire par le propriétaire :
- Dans Search Console, demander l'indexation dans cet ordre : /archives.html, l'accueil, les éditions des 20, 19, 9 et 8 décembre, l'édition du jour, puis /dossiers/energie-et-nucleaire.html et /dossiers/musique.html (quota quotidien).
- Ouvrir Paramètres, puis Statistiques sur l'exploration : relever le nombre de requêtes par jour depuis le 1er décembre.
- Décider : règle des titres longs, liste des dossiers au bas de L'actualité.

Ce que l'on ne sait pas encore :
- Cause du ralentissement de l'exploration (statistiques non accessibles par l'API).
- Si les indexations des 21 et 24 décembre viennent de vos demandes manuelles.
- Raison exacte du refus des deux dossiers par Google.

Prochain contrôle : 2027-01-04.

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

## Requêtes principales

- « les scénarios » : 0 clic(s), 6 impression(s), position 30,8
- « percées ia ml cette semaine » : 0 clic(s), 6 impression(s), position 11
- « scenarii » : 0 clic(s), 6 impression(s), position 94,8
- « des scénarios » : 0 clic(s), 5 impression(s), position 26,8
- « scénarios » : 0 clic(s), 5 impression(s), position 28,6
- « scenqrio » : 0 clic(s), 3 impression(s), position 90
- « 3 scenarios » : 0 clic(s), 2 impression(s), position 5
- « droite et centre 2027 » : 0 clic(s), 2 impression(s), position 87

## Pages les plus vues

- `/le-projet.html` : 42 impressions, 0 clic(s), position 17,9
- `/` : 15 impressions, 0 clic(s), position 59,6
- `/en/archives/2026-08-08.html` : 15 impressions, 0 clic(s), position 6,5
- `/archives/2026-09-10.html` : 13 impressions, 0 clic(s), position 6,8
- `/en/archives/2026-08-30.html` : 11 impressions, 0 clic(s), position 9,9
- `/en/archives/2026-09-15.html` : 9 impressions, 0 clic(s), position 9,8
- `/en/archives/2026-09-24.html` : 8 impressions, 0 clic(s), position 3,6
- `/contact.html` : 7 impressions, 0 clic(s), position 35,9

## Indexation page par page

- `/` : ok
- `/archives.html` : ok
- `/actualite.html` : ok
- `/climat.html` : ok
- `/guide-pedagogique.html` : ok
- `/le-projet.html` : ok
- `/culture.html` : ok
- `/glossaire.html` : ok
- `/archives/2026-12-31.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 2 j
- `/archives/2026-12-30.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 3 j
- `/archives/2026-12-29.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 4 j
- `/archives/2026-12-28.html` : ok, publiée il y a 5 j
- `/archives/2026-12-27.html` : ok, publiée il y a 6 j
- `/archives/2026-12-26.html` : ok, publiée il y a 7 j
- `/archives/2026-12-25.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 8 j
- `/archives/2026-12-24.html` : ok, publiée il y a 9 j
- `/archives/2026-12-23.html` : ok, publiée il y a 10 j
- `/archives/2026-12-22.html` : ok, publiée il y a 11 j
- `/archives/2026-12-21.html` : ok, publiée il y a 12 j
- `/archives/2026-12-20.html` : ok, publiée il y a 13 j
- `/archives/2026-12-19.html` : inconnue (Google ne reconnaît pas cette URL), publiée il y a 14 j
- `/archives/2026-12-18.html` : ok, publiée il y a 15 j
- `/archives/2026-12-17.html` : ok, publiée il y a 16 j
- `/archives/2026-12-16.html` : ok, publiée il y a 17 j
- `/archives/2026-12-15.html` : ok, publiée il y a 18 j
- `/archives/2026-12-14.html` : ok, publiée il y a 19 j
- `/archives/2026-12-13.html` : ok, publiée il y a 20 j
- `/archives/2026-12-12.html` : ok, publiée il y a 21 j
- `/decryptages/` : ok
- `/decryptages/2027-01-02-vastes-frappes-americaines-et-israeliennes-contre-liran.html` : inconnue (Google ne reconnaît pas cette URL)
- `/decryptages/2027-01-01-budget-2027-plus-dimpot-pour-des-retraites-et-des-licencies.html` : ok
- `/decryptages/2026-12-31-voitures-chinoises-washington-les-bannit-jusquen-2042.html` : ok
- `/decryptages/2026-12-31-enfants-et-reseaux-sociaux-quels-pays-les-interdisent-deja.html` : ok
- `/decryptages/2026-12-30-cinema-dou-viennent-30-millions-dentrees-de-plus.html` : ok
- `/decryptages/2026-12-28-pourquoi-les-etats-unis-frappent-cuba-lile-des-vacances.html` : ok
- `/decryptages/2026-12-27-frappe-israelienne-a-beyrouth-le-chef-du-hezbollah-vise.html` : ok
- `/decryptages/2026-12-26-missile-russe-abattu-lotan-muscle-sa-defense.html` : ok
- `/decryptages/2026-12-24-presidentielle-2027-david-lisnard-son-programme-et-les-critiques.html` : ok
- `/decryptages/2026-12-24-guerre-en-ukraine-pourquoi-spacex-bride-starlink.html` : ok
- `/dossiers/asie.html` : ok
- `/dossiers/autres-sports.html` : ok
- `/dossiers/budget-de-la-france.html` : ok
- `/dossiers/cinema-et-series.html` : ok
- `/dossiers/climat-et-meteo.html` : ok
- `/dossiers/cybersecurite.html` : ok
- `/dossiers/energie-et-nucleaire.html` : ok
- `/dossiers/epidemie-ebola-en-rdc.html` : ok
- `/dossiers/espace-et-astronomie.html` : ok
- `/dossiers/extreme-droite-en-europe.html` : ok
- `/dossiers/football.html` : ok
- `/dossiers/intelligence-artificielle.html` : ok
- `/dossiers/jeux-video.html` : ok
- `/dossiers/livres-et-theatre.html` : ok
- `/dossiers/mouvement-lyceen.html` : ok
- `/dossiers/musique.html` : ok
- `/dossiers/presidentielle-2027.html` : ok
- `/dossiers/proche-orient.html` : ok
- `/dossiers/reseaux-sociaux.html` : ok
- `/dossiers/television.html` : ok
- `/dossiers/trump-et-etats-unis.html` : ok
- `/dossiers/ukraine-et-russie.html` : ok

Le compteur « indexées » des plans du site n'est pas fiable : l'inspection page par page fait foi.
