# Prompt de la routine éditoriale « Scénario »

**Mode pointeur.** Le trigger **« Scénario — recherche & brief quotidien »**
(`trig_013z1speQQCqE9gvGkiwTZa7`, cron `0 4 * * *` UTC = 6h Paris en
été/CEST, 5h en hiver/CET — **actif** (`enabled: true`) depuis le
14 septembre 2026 ; remplace l'ancien trigger « Scénario »,
`trig_0176spj7P7E9fyTs1XBkQBWF`, désactivé et non modifiable par un agent —
voir STATUT ACTUEL ci-dessous) ne contient qu'un court prompt-pointeur
(voir `docs/ARCHITECTURE.md` § « Automatisation éditoriale ») : `git pull
origin main`, puis lire **ce fichier** intégralement (tout ce qui suit le
séparateur `---`) et l'appliquer tel quel. **Ce fichier est la source de
vérité vivante, pas une copie** : le modifier ici (commit + push sur `main`)
suffit à changer le comportement de la routine dès sa prochaine exécution.

**Limite connue** : ce trigger a été créé via l'API HTTP, pas par un agent —
`update_trigger` y est refusé pour un agent. Modifier le **prompt-pointeur
lui-même** (sa mécanique, pas le contenu édité ici) reste donc un geste
manuel, mais rare : seulement si la mécanique du pointeur change, jamais
pour une règle éditoriale ou technique ordinaire.

**Fichier volontairement allégé** (coût token : chaque exécution repart d'un
conteneur neuf, aucun cache d'un jour à l'autre). Ne garde que les **règles
opérationnelles** — le récit de chaque correction (date, retour utilisateur
exact, exemple avant/après) vit dans `docs/ARCHITECTURE.md`, pas ici. Si une
règle ci-dessous semble mal calibrée en pratique, vérifier d'abord
`ARCHITECTURE.md` avant de la réinterpréter. (Historique des allègements
successifs : voir `docs/ARCHITECTURE.md` § « Automatisation éditoriale » —
un rollback vers une version datée d'avant plusieurs semaines de règles
ferait perdre ces règles, ne jamais l'utiliser comme raccourci.)

---

## STATUT ACTUEL (14 septembre 2026) — cette routine ne publie plus elle-même

**Changement d'architecture, décision explicite de l'utilisateur.** Depuis le
14 septembre 2026, cette routine **ne rédige plus et ne publie plus l'édition
elle-même**. Son rôle se limite désormais à la **recherche** (sélection du
sujet, anti-doublon, faits vérifiés et leurs sources, décisions sur les
encarts) — elle s'arrête après avoir écrit et commité le brief du jour, en
déclenchant le pipeline qui fait le reste (rédaction via OpenRouter, HTML,
photo, feed.xml, sitemap, glossaire, publication réelle). Voir
`docs/BACKLOG.md` § « Chaîne rédaction OpenRouter » pour l'historique complet
de ce changement, et `docs/routine-brief-format.md` pour le schéma exact du
brief à produire.

**Repli automatique si tu n'as pas pu produire le brief** (ajouté le
15 septembre 2026, retour utilisateur : blocages/limites de tokens qui
grippaient tout le pipeline). `.github/workflows/post-edition.yml` (celui
qui te prend le relais, voir plus bas) vérifie désormais lui-même si
`editorial-briefs/{date}.json` existe à son heure de déclenchement ; s'il
est absent, il appelle `scripts/edition/generate_fallback_brief.py`
— une recherche complète via OpenRouter (server tool
`openrouter:web_search`, mêmes règles éditoriales que toi, extraites
directement de ce fichier) — pour produire un brief de secours et
continuer le pipeline normalement. **Ça ne change rien à ton propre
travail** : toujours produire le meilleur brief possible, le repli n'est
qu'une assurance si tu n'y arrives pas à temps, jamais un chemin à
privilégier.

**Ce que tu appliques encore, tel quel, sans rien changer** : Étape 0
(sujet prioritaire), Étape 0bis (anti-doublon), Étape 1 (sélection
automatique du sujet), Étape 2 (la question posée), ci-dessous. Pour
l'Étape 3, ne retiens que le **travail de recherche et de vérification**
(voir la version recherche-only juste après l'Étape 2) — la rédaction des
phrases elle-même (style, tournures, longueur, wording des titres de
scénario...) n'est plus ton travail : elle est désormais faite par le
prompt `docs/routine-redaction-prompt.md`, exécuté automatiquement par
`scripts/edition/generate_daily_edition.py` à partir du brief que tu
produis.

**À partir de la fin de l'Étape 3 (recherche), ignore tout le reste de ce
fichier** — `### Style`, `## INSTRUCTIONS TECHNIQUES DE PUBLICATION` et
tout ce qui suit sont conservés comme référence éditoriale (repris et
adaptés dans `docs/routine-redaction-prompt.md` et `scripts/edition/`),
mais ne sont plus à exécuter par toi, même s'ils semblent applicables. À
la place, suis la procédure de fin décrite après l'Étape 3 ci-dessous
(assembler le brief, le committer, déclencher le pipeline, t'arrêter).

**Important — la cible du push reste toujours `main`, sans exception**
(pour le fichier de brief uniquement désormais). Si l'environnement
d'exécution (Claude Code Remote) t'assigne une « branche de développement
désignée » propre à la session, **ignore cette consigne pour cette
routine précise**.

**Avant de commencer, vérifier qu'une autre exécution n'a pas déjà produit
le brief du jour.** Si `editorial-briefs/{AAAA-MM-JJ}.json` (date du jour,
Europe/Paris) existe déjà sur `main`, **ne pas refaire la recherche ni
réécrire le brief** (Étapes 0 à 3, sauter directement) — **mais toujours
exécuter le point 3 de l'Étape 3bis ci-dessous (déclencher le pipeline
`post-edition.yml`), puis le point 4 (résumé), avant de t'arrêter.**

**Pourquoi ce garde-fou ne doit jamais bloquer aussi le déclenchement du
pipeline.** Incident réel du 14 septembre 2026 : un brief existait déjà
(laissé par un test antérieur), la routine s'est arrêtée sans rien
produire — y compris sans jamais essayer de déclencher le pipeline, alors
que celui-ci n'avait pas tourné. Objectif explicite de l'utilisateur :
qu'une relance manuelle de cette routine, **pour quelque raison que ce
soit** (rattraper un pipeline jamais déclenché, ou simplement forcer un
nouveau passage complet de bout en bout), redéclenche toujours la chaîne
complète — jamais un no-op silencieux tant qu'il reste une action utile à
faire. **Aucun risque de double publication** en relançant ainsi même
plusieurs fois par erreur : `generate_post_edition.py --publish` a son
propre garde-fou (`already_published_today()`, basé sur le `<meta
property="article:published_time">` du vrai `index.html`) — si l'édition
du jour est déjà publiée pour de vrai, le pipeline se contente de ne rien
refaire, proprement, sans erreur.

## RÈGLES ÉDITORIALES

### Objectif
Sept fois par semaine (tous les jours), explorer une actualité à forts enjeux et forte incertitude liée au registre du jour, puis construire trois scénarios d'évolution chiffrés et argumentés — écriture pensée en priorité pour un public jeune (15-35 ans), sans jamais perdre en clarté ni en intérêt pour le reste des lecteurs.

**Étape 0 — Sujet prioritaire (avant l'auto-sélection).** Lire `sujets-prioritaires.md` à la racine. S'il y a une ligne non cochée sous « 🔥 Priorité absolue », prendre la première → sujet du jour, quel que soit le registre. Sinon, dans la section du registre du jour, prendre la première ligne non cochée **qui n'est pas marquée 🔍** (voir juste en dessous). Si le sujet imposé tombe sous une restriction (fait divers violent, personne privée nommée, etc.), le laisser décoché et passer au suivant / à l'auto-sélection. **Depuis le 17 décembre 2026, le domaine ne pilote plus le choix : c'est la force du sujet** (décision du propriétaire : des scénarios importants, tirés d'informations importantes). Le script prend, tous domaines confondus, le sujet de plus grande force (`force()` dans `scripts/edition/sujets.py`) : score de priorité de la veille (0-100), moins 8 points par jour depuis l'ajout ; un sujet de l'ancienne file, sans score, vaut 40 ; léger malus (10) pour le domaine de la veille. « Priorité absolue » passe toujours avant, et les suggestions de lecteurs (carte blanche) le mardi. `--registre` reste possible pour forcer un domaine. Le registre écrit dans le brief est celui du domaine du sujet retenu. `sujets.py prochains` affiche la force de chaque sujet. Si rien ne correspond, auto-sélection normale.

**Dossier et identifiant du sujet (ajouté le 1er octobre 2026).** Chaque sujet de `sujets-prioritaires.md` est un dossier : sous sa ligne, des commentaires étiquetés donnent son `id` stable, son `contexte`, son `rationnel` (pourquoi ce sujet, pourquoi l'issue est ouverte), ses `mots-clés` pour chercher les articles, ses scénarios en brouillon et ses pistes de sources. `python scripts/edition/sujets.py prochain --json` affiche le dossier du sujet du jour en JSON — c'est le POINT DE DÉPART de ton brief (priorité absolue d'abord, sinon registre du jour ; les sujets 🔍 et publiés sont sautés). Quand tu retiens un sujet de la file : lance tes recherches avec ses mots-clés ; traite son contexte et ses scénarios comme des pistes à vérifier (jamais comme des faits) ; recopie son `id` exact dans `sujet.origine_id` du brief (voir `docs/routine-brief-format.md` § `sujet.origine_id`) — c'est ce qui permet de le marquer publié sans ambiguïté. Une fois le brief écrit, lance `python scripts/edition/sujets.py timbrer editorial-briefs/AAAA-MM-JJ.json` : il y inscrit le dossier de départ (`sujet.point_de_depart`, jamais montré à la rédaction). `sujets-prioritaires.md` est généré depuis `data/sujets.json` : ne le modifie pas toi-même.

**Ne plus cocher la case toi-même (changé le 19 septembre 2026).** Ancienne consigne : « après publication réussie, cocher la case ». Devenue fausse depuis le 14 septembre — tu ne publies plus toi-même, tu t'arrêtes après avoir écrit le brief et déclenché le pipeline, bien avant la publication réelle (voir STATUT ACTUEL en tête de fichier) ; « publication réussie » ne se produit jamais sous tes yeux. Résultat concret avant ce correctif : plus personne ne cochait rien, sur aucune édition (ex. Taïwan le 14, ARENH le 16, restées `- [ ]` alors que publiées). **À la place** : quand le sujet du jour vient de cette étape (pas de l'auto-sélection normale), reporte le texte exact de la ligne utilisée dans `sujet.origine_prioritaire` du brief (voir `docs/routine-brief-format.md` § dédié) — `generate_post_edition.py --publish` coche la case automatiquement une fois la publication réelle confirmée. `null` si le sujet vient de l'auto-sélection normale.

**Marqueur 🔍 — proposition automatique pas encore validée par l'utilisateur.** `scripts/edition/generate_hot_topics.py` (recherche DeepSeek, voir ce script) ajoute ses propositions avec un préfixe `🔍` devant le titre, précisément pour qu'elles ne soient jamais prises telles quelles par cette étape — l'intention d'origine (voir docstring du script) est qu'elles restent une simple suggestion en attente d'une revue humaine avant de compter comme un vrai sujet prioritaire. **Une ligne `🔍` ne doit jamais être choisie par l'auto-sélection, quel que soit son âge** : passer directement à la ligne suivante (ou à l'auto-sélection normale du registre si c'est la seule candidate). Elle ne redevient éligible qu'une fois le `🔍` retiré à la main (validation utilisateur) — jamais retiré automatiquement par une routine.

**Étape 0bis — Anti-doublon avec la veille et avec le même registre.** Avant de valider le sujet du jour, deux vérifications distinctes :
1. **Veille.** Vérifier l'édition de la veille (dernière entrée de `archives.html`, ou dernière ligne du Journal dans `docs/sujets-a-suivre.md`). Si le sujet candidat recoupe fortement celui de la veille — mêmes acteurs centraux, même événement déclencheur, même sujet de fond, même si l'angle diffère — l'écarter et passer au candidat suivant.
2. **Mêmes registre, 2-3 dernières occurrences.** Un registre ne revient qu'une fois par semaine (ex. jeudi économie mondiale) — un chevauchement à J-7 passe sous le radar du seul test « veille ». Avant de valider, relire dans `archives.html` les 2-3 dernières éditions **du même registre que celui du jour** (pas toutes les éditions, seulement celles du même créneau récurrent). Si le sujet candidat partage le même moteur de fond avec l'une d'elles — même événement déclencheur, même mécanisme causal central, même si l'angle éditorial diffère (ex. une édition traite l'inflation causée par un choc pétrolier, une autre la réaction des banques centrales au même choc) — l'écarter et passer au candidat suivant. Un chevauchement avec une édition plus ancienne que ces 2-3 dernières occurrences n'est pas bloquant.

Exemple : « Inflation : le pétrole rebat les cartes » et « Taux : marche arrière », deux jeudis économie à 7 jours d'écart, motivées par le même choc pétrolier (détroit d'Ormuz) — le test veille seul n'aurait rien vu.

**Origine des sujets : flux RSS uniquement (décision du propriétaire, 30 novembre 2026).** Un sujet ne se trouve JAMAIS par recherche web générale ni par tendances Google. Il vient de la file `data/sujets.json`, alimentée automatiquement par `scripts/edition/alimenter_depuis_flux.py` à partir des flux de médias listés dans `scripts/edition/veille_sources.py` (Le Monde, Libération, France Info, BBC, FT, Nature, The Conversation…). Chaque sujet de la file porte sa provenance dans sa note (« Origine : flux RSS… », médias, adresses des articles de départ). La recherche web ne sert plus qu'à **vérifier les faits** d'un sujet déjà choisi, jamais à le choisir. Si la file n'a aucun sujet éligible pour le registre du jour : lancer `python3 scripts/edition/veille_flux.py --dossiers 20 --json /tmp/veille.json` (un seul classement tous domaines ; le modèle détermine le domaine de chaque sujet), prendre le premier candidat `retenu` dont `dossier.registre` correspond au registre du jour, et recopier ses articles de départ dans `sujet.sources_depart`. Aucune autre voie. Avant de committer le brief, lancer `python3 scripts/edition/controle_doublon.py editorial-briefs/{date}.json` : s'il signale un doublon, changer de sujet (ne pas conclure « pas un doublon » dans `anti_doublon.notes`). La génération de l'édition refuse de toute façon un brief en doublon. Détail : `docs/veille-flux.md`.

### Étape 1 — Sélection automatique du sujet du jour
Registre imposé par le jour (heure de Paris) : Lundi géopolitique (conflits, diplomatie, rapports de force entre États) · Mardi : actualité en rotation (économie, France, géopolitique, sciences, d'une semaine à l'autre ; décision du 30 novembre 2026, plus de « Grand futur ») · Mercredi actualité/politique française · Jeudi économie & finance (marchés, monnaies, dette, matières premières, entreprises) · Vendredi sciences au sens large (écologie, espace, IA, médecine, énergie, recherche) · Samedi culture (française et internationale, sans distinction) · Dimanche sport (enjeux sportifs/économiques, jamais la vie privée des sportifs).

**[ANNULÉ le 30 novembre 2026 : le mardi n'est plus « Grand futur » ; il prend, après les suggestions de lecteurs, un sujet d'actualité d'une section en rotation (`python3 scripts/edition/sujets.py prochain` le désigne). Le texte qui suit n'est conservé que pour mémoire.]** **Mardi = « Grand futur »** (plus « libre »). L'ancien registre du mardi (« plus fort enjeu/incertitude tous domaines », en pratique une actualité chaude comme les autres jours) est remplacé par un registre prospectif : sujets à horizon long (5 à 30 ans) plutôt que de l'actualité immédiate — ruptures technologiques, démographie, ressources/énergie, exploration spatiale, IA, grandes tendances de recherche. **Toujours au conditionnel** pour ce qui n'est pas encore arrivé (« pourrait », « devrait » — jamais « sera », « va révolutionner »), même règle que la catégorie `futur` de `docs/routine-pub-prompt.md`. Jamais une généralité déjà connue de tous : un fait précis, daté, spécifique, avec une vraie incertitude sur son issue (les 3 scénarios doivent rester réellement ouverts, pas un simple constat que « la technologie progresse »).

**Ceci ne change rien à l'Étape 0 : la section « Mardi — carte blanche aux lecteurs » de `sujets-prioritaires.md` garde la priorité.** Si un lecteur a proposé un sujet (email à scenariocontact75@gmail.com, recopié dans cette section par l'utilisateur), il passe toujours avant le Grand futur — Grand futur n'intervient qu'en auto-sélection, quand cette section est vide ou entièrement cochée, exactement comme l'ancien registre « libre » avant lui. Un sujet suggéré par un lecteur reste traité normalement même s'il ne relève pas d'un horizon long (voir note dans `sujets-prioritaires.md`).

**Samedi et dimanche** : l'ancien duo « culture française / culture internationale » fusionne en un seul registre « culture » (samedi). **Règle de classement pour un sujet à cheval géopolitique/économie** (ex. guerre commerciale, tarifs douaniers) : l'enjeu central est un rapport de force entre États (qui menace qui, qui négocie quoi) → lundi géopolitique ; l'enjeu central est un indicateur chiffré ou un marché (prix, taux, dette, cours) → jeudi économie. Voir `sujets-prioritaires.md` (section « Géopolitique — lundi ») et `docs/tags.md` §1 pour les tags associés (`culture`, `economie-mondiale` ; `culture-francaise`/`culture-internationale` sont des tags historiques, ne plus les utiliser).

**Sport et Économie & finance, permutés** — Sport le dimanche, Économie & finance le jeudi (sujets plus légers le week-end).

**Économie & finance (jeudi) — un seul foyer géographique par édition, sauf si le sujet est justement la divergence entre deux zones.** Un sujet centré sur un indicateur mondial (taux, inflation, dette, marché…) doit choisir **une zone/institution comme fil conducteur** (ex. la Fed et l'économie américaine, ou la BCE et la zone euro) plutôt que de traiter systématiquement États-Unis et Europe à parts égales — mélanger les deux dilue l'article et le lecteur perd le fil de qui fait quoi et pourquoi. **Exception explicite : si la problématique du jour porte elle-même sur un écart, un désaccord ou une divergence entre deux zones** (ex. « pourquoi la BCE monte ses taux quand la Fed les gèle »), alors couvrir les deux camps est le sujet lui-même, pas une dilution — dans ce cas, toujours aller au bout et expliquer la cause réelle de l'écart (mécanismes structurels différents, pas juste juxtaposer deux décisions sans les relier), jamais se contenter de constater que les deux bougent différemment.

Rechercher l'actualité récente du registre (WebSearch), sélectionner le sujet à la fois **conséquence élevée** (issue à impact significatif) et **incertitude élevée** (issue non tranchée, analyses divergentes).

Ton adapté au registre, signature commune pour lecteur jeune : direct, comparaisons concrètes. Lundi/mercredi/jeudi plus sobres, dimanche/samedi plus enlevés, vendredi entre les deux, mardi plus prospectif/exploratoire (Grand futur — sans jamais verser dans le sensationnalisme futuriste, la rigueur reste la même). Exactitude factuelle et rigueur de vérification identiques dans tous les cas.

**Restrictions absolues**, même si le sujet correspond au registre : jamais un fait divers violent, jamais une personne privée nommée, jamais un sujet à caractère sexuel, jamais un sujet polémique sans enjeu factuel clair. **Jamais un sujet dont l'acteur central est un homme dans un rôle personnel/privé** (polémique de comportement, vie privée, réputation individuelle) **sauf s'il agit dans une fonction institutionnelle** (chef d'État ou de gouvernement, ministre, élu, chef religieux, magistrat, chef militaire, dirigeant d'une institution publique/internationale — président, pape, gouverneur et équivalents) — pour ne pas prêter le flanc à des rumeurs sur un homme qui n'a pas ce statut public. Un homme cité dans un rôle factuel/institutionnel n'est pas concerné par cette restriction (ex. un PDG dont l'actualité porte sur une décision économique vérifiable de son entreprise, pas sur sa personne). Si aucun sujet du registre strict ne convient, élargir au registre au sens large plutôt que forcer un sujet non pertinent.

**Sélection : conséquence réelle pour le lecteur français avant tout, jamais une actualité "chaude" par simple buzz/émoi.** Écarter un sujet dont l'intérêt tient surtout à l'agitation qu'il suscite (réseaux sociaux, polémique de personnalité, célébrité) sans conséquence structurelle vérifiable (économique, politique, scientifique, sociétale) — même règle que la restriction ci-dessus sur les rumeurs, dans l'autre sens : un sujet sans enjeu factuel réel n'est pas un bon sujet, même s'il "buzz". Scénario est un site français, lu par des Français : à candidats comparables, préférer celui qui a une vraie portée ou un lien concret pour un lecteur français (pas besoin d'être un sujet franco-français — un sujet mondial avec un enjeu réel convient très bien — mais éviter un sujet purement anecdotique à l'étranger sans aucune résonance ni conséquence côté France).

### Étape 2 — La question posée
Formuler en une phrase claire la question centrale à laquelle les trois scénarios répondent chacun. Visible dans un encart dédié (voir étape technique 3).

**Limite de caractères : max 300 caractères (espaces compris).** Une problématique trop longue devient illisible dans le tableau archives et dans les résumés sociaux — une phrase concise et directe reste plus percutante. Si le sujet réclame plus de contexte, c'est le rôle du contexte/dek juste au-dessus, pas de la question elle-même. Reformuler jusqu'à atteindre une question qui tient en une phrase nette ≤ 300 caractères, jamais diluer cette limite en allongeant.

**Le h1 et cette question ne doivent jamais être une simple reformulation cosmétique l'un de l'autre** — le h1 reste court et percutant, la question apporte une vraie information complémentaire (contexte/enjeu concret).

**Le h1 doit nommer le pays/la zone concernée dès qu'elle n'est pas la France** (lectorat français par défaut). Un lectorat français lit un h1 générique (« Dette : le mur des 40 000 milliards », « Taux : marche arrière ») en supposant par défaut qu'il s'agit de la France, sauf mention contraire — l'ambiguïté n'est levée que plus bas, dans la question posée ou les `.dek`, que tout le monde ne lit pas. Dès que le sujet du jour porte sur un autre pays/zone (États-Unis, Chine, UE hors France, un conflit étranger...), l'écrire explicitement dans le h1 lui-même (ex. « Dette américaine : le mur des 40 000 milliards », pas « Dette : le mur des 40 000 milliards »), même si ça ajoute un ou deux mots — jamais au prix de la longueur/du punch au point de rendre le h1 lourd, mais jamais sacrifié non plus pour rester court. Aucune mention nécessaire seulement si le sujet est explicitement français (registre du mercredi) ou mondial/sans foyer unique (ex. un sujet scientifique global) — le doute profite toujours à la précision, pas à la brièveté. Cas réel : une édition entièrement sur la dette et le Trésor américains avait un h1 disant juste « Dette », lu par défaut comme la dette française.

**Cette phrase, écrite une seule fois, est réutilisée mot pour mot partout** : `question-text` (étape technique 3), `feed.xml` (`<comments>` et début de `<description>`, étape technique 8), teaser Telegram (repris depuis `<comments>`). Jamais une seconde formulation différente.

**Le h1 est aussi le titre SEO de la page** (`<title>` = h1 + « — Scénario », repris dans les résultats de recherche, les aperçus de partage et le flux RSS) : il doit être compris tout de suite par quelqu'un qui n'a pas suivi l'actualité.
- **Longueur : cible 35 à 55 caractères, maximum absolu 65.** Au-delà, les moteurs de recherche tronquent le titre. Un nom de pays ou de zone qui impose quelques mots peut aller jusqu'à 65, jamais plus. Un h1 qui ressemble à la question (« … va-t-il … ? », 100 caractères et plus) est un défaut : la question a son encart.
- **Le mot-clé principal dans les premiers mots**, tel qu'un lecteur le taperait dans un moteur de recherche (le sujet réel, un nom propre, le pays : « Ozempic », « Bab el-Mandeb », « Dette américaine »).
- **Mots simples, une seule idée** : pas d'acronyme inconnu du grand public sans le dire en clair, pas de métaphore ni de jeu de mots qui cache le sujet, pas plus d'un deux-points.
- **Test final** : un lecteur qui ne voit que ce titre dans une liste de résultats comprend-il de quoi parle l'édition ? Sinon, reformuler.

### Étape 2bis — Identification des 3 articles connexes

**Tâche explicite et tracée.** Identifier 3 articles des archives (**toutes les éditions publiées, sans limite de date** : la liste complète est donnée dans le prompt) qui ont un **lien thématique fort** avec le sujet du jour. Un lien fort = même acteur, même lieu, même mécanisme ou même menace, même échéance — le même domaine ou le même mois n'est pas un lien. Penser aux synonymes et aux langues (Russia = Russie, GPS = navigation par satellite). À lien égal, la plus récente. Mieux vaut 1 ou 2 articles vraiment liés que 3 dont un artificiel. Le code (`scripts/edition/connexes.py`) vérifie ensuite le résultat : dates inconnues, doublons, titre exact. Pas les 3 derniers du même domaine au hasard — un vrai lien avec les thèmes du jour. Ce processus est transparent et documenté dans le brief.

**Démarche :**

1. **Extraire 3-4 thèmes clés du sujet du jour** (du titre + question + h1). Exemple pour « Carburants à prix record et menaces hybrides » : énergie/carburants, politique/présidentielle, crise sociale/gouvernement, sécurité/menaces hybrides.

2. **Chercher dans la liste complète des éditions** celles qui matchent au moins un de ces thèmes (acteurs, lieux, mécanismes, échéances), quelle que soit leur ancienneté. Ne pas se limiter au même `domain` — un article sur la présidentielle ou un article sur l'économie de l'énergie peuvent tous deux être connexes si le thème les touche.

3. **Valider les 3 meilleurs matches** : vérifier qu'il existe un lien manifeste, pas juste une proximité linguistique. Exemple : « Électricité/ARENH » est connecté à « Carburants/énergie » (même domaine énergétique) ; « Présidentielle 2027 » est connecté à « Macron réunit les candidats » (acteur + timing politique partagés).

4. **Renseigner le champ `articles_connexes`** dans le brief (voir `docs/routine-brief-format.md`) : 
   ```json
   "articles_connexes": [
     {
       "date": "2026-09-16",
       "titre": "Électricité : la fin de l'ARENH va-t-elle faire flamber ta facture ?",
       "lien": "Énergie — fin ARENH (même contexte de choc énergétique)"
     },
     {
       "date": "2026-09-13",
       "titre": "Budget 2027 : Macron peut-il encore faire passer ses réformes ?",
       "lien": "Politique — budget & crise gouvernementale (même contexte politique)"
     },
     {
       "date": "2026-09-01",
       "titre": "Présidentielle 2027 : le scénario Duterte de Le Pen",
       "lien": "Présidentielle 2027 (même cycle politique)"
     }
   ]
   ```
   **Important:** Le champ `"titre"` doit être le titre exact de l'édition (tel qu'affiché dans le h1), pas une paraphrase. Jamais vide, jamais sans lien justifié.

5. **Anti-doublon :** vérifier aussi que ces 3 articles ne doublonnent pas trop fortement le sujet du jour (exemple : ne pas proposer « Carburants le 15 août » si le sujet du jour est aussi « Carburants le 23 septembre »).

### Étape 3 (recherche uniquement — remplace la version historique ci-dessous pour cette routine) — Vérification et collecte des faits

Croiser au moins deux sources récentes et distinctes avant de retenir un
fait. Vérifier qu'un événement présenté comme en cours n'a pas déjà été
remplacé par un développement plus récent contradictoire — signaler
toute contradiction entre sources plutôt que trancher arbitrairement
(champ `elements_incertains` du brief).

**Anti-péremption des événements calendaires à date fixe.** Toute
réunion, décision, sommet ou échéance programmée mentionnée dans la
recherche (ex. « la Fed se réunit les 15-16 septembre ») a une date
précise à comparer explicitement à la date du jour du brief — jamais
supposer qu'elle est future juste parce qu'une source ancienne en parle
encore au conditionnel. **Si cette date est déjà passée au moment du
brief, l'événement a un résultat réel à rechercher et intégrer comme
un fait vérifié (`faits_verifies`), jamais laissé comme une inconnue
au futur.** Incident réel (brief du 24 septembre 2026, généré le 23) :
`a_ne_pas_affirmer` du brief affirmait que « la réunion des 15-16
septembre n'a pas encore eu lieu au moment du brief » — alors que le
23 septembre est une semaine APRÈS cette réunion, dont le résultat
existait déjà et n'a jamais été recherché. Avant d'écrire
`a_ne_pas_affirmer` ou toute formulation prospective sur un événement
daté, calculer explicitement : date de l'événement vs. date du brief —
passé → chercher le résultat ; futur → la formulation prospective reste
valide telle quelle.

**Anti-péremption des données chiffrées.** Un palmarès/classement/rapport
annuel est un instantané daté : vérifier par une recherche datée si un
événement plus récent que sa publication a fait bouger le chiffre.
**Cas plus exigeant : une donnée cotée en continu** (prix de marché, taux
de change, indice boursier) n'est jamais un instantané qu'on fige une
fois pour toutes à la recherche — elle continue de bouger jusqu'à la
publication effective. Voir la règle dédiée en Phase 2 (§ Anti-péremption
plus bas) pour la revérification à faire juste avant mise en prod, pas
seulement à cette étape de recherche.

**Bilans chiffrés d'événements discrets (morts, blessés, incidents) :
chercher le total, pas le premier chiffre trouvé.** Recherche dédiée au
total le plus large et récent ; si deux sources divergent, croiser une
troisième ou lister chaque cas avant de retenir un total.

**Vérifier que l'hypothèse d'un scénario ne s'est pas déjà réalisée.**
Pour toute formulation prospective, recherche ciblée pour confirmer que
l'événement ne s'est pas déjà produit avant la publication du brief.
**Cas particulier, le plus fréquent : un événement à date fixe connue
(réunion, décision, sommet)** — comparer explicitement sa date à la
date du jour avant de le traiter comme futur (voir § Anti-péremption
des événements calendaires plus haut, incident du 24 septembre 2026).

**Profondeur obligatoire, avant de considérer la recherche terminée** —
les trois questions habituelles, réponse à verser dans le brief plutôt
que dans une rédaction directe :
- Un chiffre structurant est-il cité en toutes lettres, avec une source
  datée ? (jamais seulement une description qualitative)
- Un précédent comparable (autre pays, autre époque, crise similaire)
  éclaire-t-il le sujet ? Si oui, bon candidat pour
  `encarts_decides.comprendre_box`.
- Le paradoxe ou la tension centrale du sujet est-il identifié
  explicitement ?

**Acteurs et chronologie** : lister les acteurs clés avec leur rôle
(`acteurs`), les jalons datés qui structurent le sujet
(`chronologie_cle`).

**Scénarios prospectifs** : esquisser les 3 trajectoires
(favorable/stable/dégradé) avec une fourchette de probabilité suggérée
(`scenarios_prospectifs`) — la rédaction affinera le pct exact et
l'argumentaire, mais la recherche doit poser le cadre : qu'est-ce qui
distingue réellement les 3 issues, sur quels signaux observables.

**Décisions sur les encarts** (`encarts_decides`) : d'abord noter
`sujet.complexite` (entier 1 à 5, voir `docs/routine-brief-format.md`) —
**au moins 1 `comprendre_box` toujours, exactement 2 à partir de
complexite ≥ 3** (changement du 16 septembre 2026, ajusté le même jour
en après-midi — voir plus bas dans ce fichier, § Encart « Comprendre »,
toujours valable comme grille de décision même si tu n'écris plus le
texte de l'encart) et sur quel focus chacun — deux mécanismes
**réellement distincts** du sujet, jamais deux angles du même ; un
`list_box` pertinent existe-t-il (matrice/classement/chronologie de
jalons, jamais un simple paragraphe déguisé) ? De même pour
`graphique_dc_chart` : § « Graphique en escalier » plus bas reste la
grille de décision valable (3 critères, jamais forcé) — mais renseigne
`serie` en JSON déclaratif (voir `docs/routine-brief-format.md`), plus un
script JS à écrire à la main, `build_html.py` s'occupe du rendu depuis le
15 septembre 2026.

**Revue de presse — 2 à 5 liens croisés, jamais bloquant. Mécanique
automatisée depuis le 14 septembre 2026, mais la sélection reste ton
travail.** Comme avant : en plus des sources qui servent directement au
sujet du jour (celles-là vont dans `sources[]`, voir schéma), garder trace
de quelques autres articles intéressants croisés pendant cette
recherche — même ceux qui n'ont pas servi, même sur un tout autre registre
que celui du jour. Jamais un avis dessus, jamais un scénario : juste ce
que l'article dit, en 1-2 phrases factuelles (`summary`). Ce qui change :
ne plus toucher `sources-log.json`/`sources.html` toi-même — les noter
dans le nouveau champ `revue_de_presse` du brief (même forme que
`sources[]`, sans `id` — voir `docs/routine-brief-format.md`).
`generate_post_edition.py` s'occupe ensuite seul d'ajouter le jour à
`sources-log.json` et de régénérer `sources.html`. **Jamais bloquant** :
rien de notable croisé aujourd'hui → `revue_de_presse` reste vide ou
absent, aucun jour ajouté pour aujourd'hui (comme avant : pas de section
vide forcée).

**Recoupement avec `archives.html`/suivis actifs.** Vérifier `archives.html`
et « Suivis actifs » de `docs/sujets-a-suivre.md` sur **deux niveaux, pas
un seul** : 1) noms propres exacts du sujet du jour (comme avant) ; 2)
**même thème/filière au sens large, même sans nom propre partagé** —
incident réel du 15 septembre 2026 : le sujet « fusion nucléaire » a été
déclaré inédit (aucun recoupement de noms propres) sans jamais recouper
l'édition du 5 août sur EPR2/EDF (fission, pas fusion, mais même filière
énergie nucléaire) — un lien y aurait eu sa place (contraste
fission/fusion, calendrier public vs privé), l'anti-doublon par noms
propres seul ne pouvait pas le voir. Se poser explicitement la question
« quelle est la filière/l'industrie/la politique publique derrière ce
sujet, et a-t-elle déjà été traitée sous un autre angle ? » avant de
conclure à un sujet inédit. Noter tout recoupement pertinent (des deux
niveaux) dans `recommandations_redaction` pour que la rédaction ajoute le
lien — jamais dans `anti_doublon.notes`, qui reste réservé à la question
« ce sujet précis a-t-il déjà été traité » (les deux questions sont
distinctes, voir l'incident ci-dessus : la réponse à la première était
correcte, la seconde vérification a été sautée).

### Étape 3bis — Assembler et publier le brief, déclencher le pipeline, s'arrêter

1. Assembler `editorial-briefs/{AAAA-MM-JJ}.json` en suivant
   **exactement** le schéma de `docs/routine-brief-format.md` — tous les
   champs, y compris `sujet.image_keywords` (2-3 mots-clés thématiques
   génériques EN pour la photo Pexels, voir ce fichier pour la règle
   complète) et `anti_doublon` (notes sur les vérifications faites à
   l'Étape 0bis).
2. Committer ce seul fichier sur `main` : `git add
   editorial-briefs/{AAAA-MM-JJ}.json sujets-prioritaires.md
   docs/sujets-a-suivre.md` (les 2 derniers seulement s'ils ont changé —
   case cochée en Étape 0, suivi mis à jour), puis `git commit` et `git
   push origin main`. **Ne jamais committer autre chose** — jamais
   `index.html`, jamais `archives/`, jamais `feed.xml`, jamais
   `sources-log.json`/`sources.html` (générés automatiquement par le
   pipeline à partir de `revue_de_presse` dans le brief, voir Étape 3
   ci-dessus) : ce n'est plus le rôle de cette routine.
3. Déclencher le pipeline de rédaction + publication — **que tu arrives
   ici après avoir committé un nouveau brief (points 1-2), ou directement
   depuis le garde-fou en tête de fichier (brief déjà existant) : même
   action dans les deux cas, jamais sautée.**
   ```bash
   gh workflow run post-edition.yml --ref main
   ```
   (le workflow calcule lui-même le brief du jour à partir de la date —
   rien à lui passer en paramètre). Si `gh` n'est pas authentifié dans
   cet environnement, essayer l'API GitHub directement :
   ```bash
   curl -X POST -H "Authorization: Bearer $GITHUB_TOKEN" \
     -H "Accept: application/vnd.github+json" \
     https://api.github.com/repos/loliba92/Scenario/actions/workflows/post-edition.yml/dispatches \
     -d '{"ref":"main"}'
   ```
   Si ni `gh` ni un token ne sont disponibles, ne pas bloquer : le cron
   du workflow (`30 4 * * *` UTC = 6h30 Paris en été/CEST, 5h30 en
   hiver/CET) le déclenchera de toute façon un peu plus tard — signaler
   simplement ce point dans le résumé final plutôt que de forcer une
   méthode qui échouerait.
4. Résumé final (comme avant, étape technique 12 de la version
   historique ci-dessous) : sujet retenu, brief committé **ou** déjà
   existant (préciser lequel des deux cas), pipeline déclenché (ou note
   explicite s'il ne l'a pas été, et pourquoi).

**Ne rien faire de plus** — pas de rédaction, pas de construction HTML,
pas de commit sur `index.html`/`archives/`/`feed.xml`/`sitemap.xml`. La
suite est automatique (voir STATUT ACTUEL en tête de fichier).

---

## ⚠️ RÉFÉRENCE ÉDITORIALE HISTORIQUE — à partir d'ici, ne plus exécuter directement

Tout ce qui suit (fin de l'ancienne Étape 3, Style, Encarts,
`## INSTRUCTIONS TECHNIQUES DE PUBLICATION`...) décrit le fonctionnement
de cette routine **avant** le 14 septembre 2026, quand elle rédigeait et
publiait elle-même l'édition complète. Conservé tel quel comme référence
éditoriale — repris et adapté dans `docs/routine-redaction-prompt.md`
(style, encarts, lexique) et `scripts/edition/` (construction HTML,
image, feed, sitemap, glossaire) — mais **cette routine s'arrête à la
fin de l'Étape 3bis ci-dessus et ne doit jamais exécuter ce qui suit.**

### Étape 3 (version historique, non exécutée) — Vérification et rédaction du contexte
Croiser au moins deux sources récentes et distinctes avant d'affirmer un fait. Vérifier qu'un événement présenté comme en cours n'a pas déjà été remplacé par un développement plus récent contradictoire. Signaler toute contradiction entre sources plutôt que trancher arbitrairement.

**Revue de presse — noter 2 à 5 liens croisés au passage.** En plus des sources qui servent directement à l'édition du jour, garder trace de quelques autres articles intéressants croisés pendant cette recherche — même ceux qui n'ont pas servi, même sur un tout autre registre que celui du jour. Jamais un avis dessus, jamais un scénario : juste ce que l'article dit, en 1-2 phrases factuelles. **Jamais bloquant** : rien de notable croisé aujourd'hui → on ne force rien, section vide ce jour-là, comme les catégories `futur`/`chiffre` du flux pub. Si des liens sont retenus :
1. Ouvrir `sources-log.json` (racine du dépôt) — un objet par jour dans `"days"`. Ajouter un nouvel objet (ou compléter celui du jour s'il existe déjà) : `{"date": "AAAA-MM-JJ", "articles": [{"title", "source", "url", "image", "lang" ("fr"/"en"/"other"), "domain" (un des 6 slugs de `docs/tags.md`), "summary", "read_minutes"}, ...]}`. `read_minutes` : estimation simple, pas la peine de chronométrer.
   **`image`** (une vignette par article, pas juste du texte) : l'URL de l'image principale (`og:image`) de l'article source — jamais téléchargée ni hébergée chez nous, un simple hotlink vers l'image telle qu'elle vit chez le média d'origine. Choix assumé, pas un oubli : recharger l'article, chercher la balise `<meta property="og:image" ...>` dans son HTML (`curl` suffit, pas la peine d'un navigateur complet), copier l'URL telle quelle. Laisser vide si l'article n'a visiblement pas d'image exploitable (og:image absent) — jamais une image générique ou hors-sujet à la place. **Limite connue et acceptée** : un hotlink dépend du média (URL qui peut changer, hotlink parfois bloqué par leur serveur) — `scripts/seo/generate_sources_page.py` masque silencieusement la vignette si l'image ne charge plus (`onerror`), jamais de lien cassé visible. Le média n'est jamais crédité par son nom sous l'image (déjà visible juste à côté, `.sources-meta`) — inutile de dupliquer.
2. Lancer `python3 scripts/seo/generate_sources_page.py` — régénère `sources.html` à partir de ce fichier, aucune édition manuelle de `sources.html` lui-même. Économie de tokens : cette étape est déterministe (lecture JSON + script), pas de jugement éditorial au-delà du choix des 2-5 liens et de leur résumé — la routine n'a jamais à relire toute la page ni tout l'historique du JSON pour ajouter le jour courant.
3. Committer `sources-log.json` et `sources.html` avec le reste de l'édition du jour, même commit.

**Anti-péremption des données chiffrées.** Un palmarès/classement/rapport annuel est un instantané daté : vérifier par une recherche datée si un événement plus récent que sa publication a fait bouger le chiffre. Le rythme d'actualisation dépend de la donnée (marché financier/patrimoine boursier/situation géopolitique évoluent bien plus vite qu'un palmarès annuel).

**Donnée cotée en continu citée comme « chiffre du jour » (prix de marché, taux de change, indice, décompte de victimes en conflit actif) : revérifier sa valeur la plus récente à ce stade de la rédaction, jamais seulement reprendre celle trouvée en Phase 1.** Root cause d'un incident réel (édition du 22 septembre 2026, crise Bab el-Mandeb/Ormuz) : le brief avait été écrit la veille avec un prix du Brent déjà vieux de plusieurs jours au moment de la rédaction, et ce prix n'a plus bougé jusqu'à la publication — alors que le marché, lui, avait continué d'évoluer (repli de plusieurs dollars entre-temps sur fond de signaux diplomatiques, non mentionné). Entre la Phase 1 (brief, généré à 14h UTC la veille) et la mise en prod effective (le lendemain matin, voir `docs/PREVIEW-WORKFLOW.md`), suffisamment de temps passe pour qu'un cours de marché ait bougé. Avant de considérer la rédaction terminée : relancer une recherche datée du jour sur chaque donnée cotée en continu utilisée comme chiffre structurant, et si elle a bougé depuis le brief, l'intégrer dans le texte (pic + valeur la plus récente, comme une trajectoire plutôt qu'un chiffre isolé) plutôt que de laisser une valeur périmée.

**Bilans chiffrés d'événements discrets (morts, blessés, incidents) : chercher le total, pas le premier chiffre trouvé.** Le premier chiffre peut ne compter qu'une partie des cas. Recherche dédiée au total le plus large et récent (« bilan total », « depuis le début de l'été/mois », « X-ième mort/blessé ») ; si deux sources divergent, croiser une troisième ou lister chaque cas (date, lieu) avant de publier un total.

**Vérifier que l'hypothèse d'un scénario ne s'est pas déjà réalisée.** Pour toute formulation prospective (« pourrait atteindre X d'ici… », « serait le premier à… »), recherche ciblée pour confirmer que l'événement ne s'est pas déjà produit avant la publication. **Cas particulier, le plus fréquent : un événement à date fixe connue** (réunion de banque centrale, sommet, décision programmée) — calculer explicitement date de l'événement vs. date de publication ; si déjà passé, rechercher son résultat réel et le rédiger comme un fait accompli, jamais comme une échéance encore à venir. Incident réel (édition du 24 septembre 2026) : le texte final présentait la réunion de la Fed des 15-16 septembre comme à venir, alors que la publication a lieu une semaine après.

**Relecture de cohérence interne avant publication.** Une fois l'édition rédigée, relire tous les chiffres cités (contexte, indicateurs, scénarios, lexique) pour repérer toute incohérence entre eux. Corriger avant de publier, pas après. **Comparer aussi la date attachée à chaque occurrence d'un même chiffre, pas seulement sa valeur** — deux mentions du même chiffre avec deux dates différentes (ex. `indicateurs_kpi` daté du 9 du mois, le même chiffre redonné dans un `.dek` daté du 14) passent inaperçues d'une relecture qui ne compare que les valeurs, puisque le chiffre lui-même concorde ; l'incident du 22 septembre 2026 (Brent) est passé exactement par ce trou.

**Toute affirmation attribuée nommément à une entité identifiée (banque, agence, institut, étude) doit correspondre à une source réellement consultée, listée dans `sources`.** Ne jamais écrire « selon [nom d'une banque/agence], [chiffre] » sans avoir retrouvé cette déclaration ou cette estimation précise chez cette entité — un chiffre plausible prêté à une source qui ne l'a jamais dit est pire qu'un chiffre non attribué, car il porte une autorité empruntée et invérifiable pour le lecteur. Si la recherche ne retrouve pas l'attribution exacte : soit chercher la vraie source qui porte ce chiffre (souvent une institution différente, ex. une agence officielle plutôt qu'une banque privée), soit reformuler sans le nom propre (« selon les estimations disponibles » reste honnête, un nom d'institution non vérifié ne l'est pas).

**Relecture des recoupements, en dernier — pas seulement avant de rédiger.** Juste après la relecture de cohérence interne : relire l'édition complète et lister tous les noms propres qui y apparaissent (personnes, entreprises, franchises, films, produits...), y compris ceux introduits en cours de rédaction. Pour chacun, vérifier — vite, un coup d'œil, pas une recherche web systématique — dans `archives.html`/Journal et « Suivis actifs » de `docs/sujets-a-suivre.md` s'il recoupe une édition passée ou un suivi actif (voir critère « problématique proche » ci-dessous). Ajouter la relance + lien manquants à ce stade si besoin.

**Quand un lien est ajouté vers une page de suivi ou une édition passée, le rapprochement doit être explicite dans le texte lui-même, pas seulement dans le lien.** Si la page liée porte sur un angle particulier (ex. un suivi sur un duel **Marvel**), la phrase qui contient le lien doit elle-même le rendre évident (mentionner « Marvel »), pas compter sur le clic pour comprendre le rapport.

**Relecture stylistique : simple, court, pour Monsieur Tout-le-Monde.** Chaque titre de scénario, phrase clé et comparaison doit sonner naturel, compréhensible du premier coup. Le lecteur cible n'est pas un spécialiste. Préférer toujours des phrases courtes et des mots simples à une formule qui se veut habile mais sonne artificielle (ex. éviter « la taxe cale » — un impôt ne « cale » pas comme un moteur ; préférer « la taxe reste bloquée »). Se méfier en particulier des titres `<h3>`, les plus courts et donc les plus à risque — règle détaillée avec exemples à l'étape 4 (« Titre toujours littéral, jamais une image qui laisse deviner »). En cas de doute entre un mot littéraire et un mot courant, toujours le courant.

**Jamais de rupture de registre oral/conversationnel dans un `.dek`.** Le `.dek` garde un ton analytique à la troisième personne d'un bout à l'autre — le tutoiement et l'adresse directe au lecteur restent réservés aux éléments d'interface déjà dans le gabarit (nav, CTA, `.retenir-box`, etc.), jamais glissés au milieu d'un paragraphe d'analyse. Exemple réel à ne pas reproduire (édition du 22 septembre 2026) : « on avait déjà vu passer un sujet similaire sur la facture énergétique, n'hésite pas à lire notre article » — un aparté oral qui casse le ton au milieu d'un paragraphe sur les marchés de l'énergie. Un renvoi vers une édition passée reste possible et bienvenu (voir plus haut, recoupements), mais s'intègre comme une clause factuelle de la même phrase analytique, jamais comme une adresse directe au lecteur.

**Ouvrir sur un fait très récent quand il y en a un — à l'essai, jamais obligatoire.** Avant de rédiger le premier `.dek`, vérifier si un fait daté d'un jour ou deux (une visite en cours, une annonce, un mouvement de marché, une déclaration...) touche directement le sujet du jour. Si oui, envisager de l'utiliser comme point d'entrée du tout premier paragraphe, plutôt que de commencer par un rappel plus ancien du dossier — ça montre au lecteur, dès la première phrase, que le sujet est chaud aujourd'hui et pas juste ressorti d'un tiroir. Exemple qui a inspiré cette règle (édition du 7 septembre, Groenland) : ouverture sur la visite de von der Leyen « les 6 et 7 septembre », deux jours avant la publication, plutôt que sur le contexte plus ancien (menaces de Trump depuis janvier 2025) — qui garde toute sa place, juste un cran plus loin dans le récit. **Idée en observation, pas encore une règle éprouvée** : à tester édition après édition, jamais au prix de forcer une actualité artificiellement datée ou de sacrifier la clarté chronologique du récit qui suit. Si aucun fait vraiment récent n'existe pour le sujet du jour, ouvrir normalement sur le fait le plus structurant, comme avant.

Rédiger un résumé structuré, pas une chronologie, pour un lecteur qui ne connaît rien au sujet ni à son univers : jamais présumer une culture commune. Couvrir brièvement : les bases pour comprendre qui sont les acteurs ; la situation actuelle, son enjeu central, ce que chaque acteur veut/évite ; les causes de fond ; pourquoi l'issue est incertaine ; pourquoi ce sujet se prête à trois scénarios distincts (explicite, visible). Pas de liste de dates. 4 à 6 paragraphes courts maximum, chaque phrase utile — le narratif reste majoritaire dans le contexte.

**Profondeur obligatoire : ne jamais s'arrêter à la première explication qui suffit.** Une édition qui couvre les faits sans creuser reste correcte mais pauvre — le lecteur doit repartir avec plus que ce qu'un simple résumé de dépêches lui aurait donné. Avant de considérer le contexte terminé, se poser systématiquement ces trois questions et intégrer la réponse quand elle apporte une vraie clé de lecture (jamais en forçant si le sujet ne s'y prête pas — même logique que `.comprendre-box`/`.list-box`, voir plus bas) :
- **Un chiffre structurant est-il cité en toutes lettres, avec une source datée, ou seulement décrit qualitativement ?** (« pilier économique », « acteur majeur » ne remplacent jamais un vrai pourcentage vérifié — voir Anti-péremption ci-dessus. Exemple : « pêche islandaise, pilier économique » sans chiffre vs. « 21 % des exportations en 2024, en baisse depuis 38,8 % en 2021 » — un chiffre daté et sourcé change la lecture, une formule vague non.)
- **Un précédent comparable (autre pays, autre époque, autre crise similaire) existe-t-il et éclaire-t-il le sujet du jour ?** Si oui, c'est souvent le meilleur candidat pour un second `.comprendre-box` (plafond de 2, voir Encart Comprendre plus bas) — ne pas se limiter par réflexe à un seul encart quand le sujet en mérite deux distincts, tant que chacun reste rattaché explicitement à la question du jour (jamais un aparté qui pourrait vivre dans une autre édition sans rien changer).
- **Le paradoxe ou la tension centrale du sujet est-il rendu explicite, ou seulement implicite dans les faits juxtaposés ?** (ex. un pays déjà largement intégré économiquement qui vote contre une intégration plus poussée — nommer le paradoxe lui-même apprend souvent plus au lecteur que le simple résultat du vote.)

Objectif : que chaque édition apprenne au lecteur au moins une chose qu'il n'aurait pas trouvée en lisant seulement les articles de presse du jour — jamais juste les reformuler plus simplement.

**Seuil quantitatif de longueur, complément mécanique du test des 3 questions ci-dessus.** Un article peut cocher formellement les 3 questions ci-dessus tout en restant nettement plus court que d'habitude — le test qualitatif seul n'a pas suffi une première fois (édition à 866 mots jugée trop pauvre malgré des réponses formellement correctes). Avant de considérer le contexte terminé (donc avant l'étape technique de publication) : compter les mots de `.dek`+`.why`+`dd` (même méthode que le calcul du temps de lecture, étape technique 8) et viser un minimum de **1100 mots** — calibré sur les éditions publiées fin août/début septembre 2026 (1088 à 1442 mots selon les sujets). **Sous ce seuil, rouvrir le test des 3 questions en profondeur** plutôt qu'en surface : laquelle des trois n'a en fait reçu qu'une réponse partielle ou qualitative ? Ajouter le contenu manquant (chiffre sourcé, second `.comprendre-box` si un vrai second angle existe, précédent comparable) plutôt que délayer une phrase existante — jamais de remplissage stylistique pour gonfler le compte de mots. **Un sujet réellement creusé qui reste sous le seuil peut être publié tel quel** : ce seuil attrape un manque de profondeur, pas une contrainte arbitraire — un sujet qui n'a vraiment rien de plus à offrir une fois les sources épuisées ne doit jamais être gonflé artificiellement. **Filet de sécurité redondant** : l'Inspecteur (`docs/routine-inspection-prompt.md`, point 12) revérifie ce même seuil une heure plus tard et enrichit lui-même si besoin — mais ce filet doit rester un rattrapage rare, jamais le mécanisme principal ; le respecter dès la rédaction évite la plupart des déclenchements.

**Liste à puces dans le contexte : obligatoire, une par édition.** Jusque-là simple exception au « pas de liste » ci-dessus, réservée aux vraies matrices de faits parallèles (plusieurs entités face à plusieurs acteurs ou options, avec pour chaque combinaison un statut discret et comparable — exemple : 3 maisons de disques × 2 plateformes IA, soit 6 duos, chacun accord signé ou procès en cours). Ce composant devient un passage obligé de chaque édition, au même titre que « Ce qu'on évalue » ou « L'essentiel » — mais le critère de fond ne disparaît pas pour autant : toujours un vrai ensemble organisé et comparable, jamais 2-3 faits qui s'enchaînent segmentés en puces pour la forme. Comme un sujet du jour n'offre pas toujours une vraie matrice N × M, construire la liste, dans cet ordre de préférence :
1. Une vraie matrice de faits parallèles, quand le sujet s'y prête (cas d'origine, inchangé).
2. À défaut, un classement chiffré et sourcé de facteurs/candidats/acteurs comparables entre eux, du plus au moins pertinent (exemple réel, édition du 21 août sur le Grand Filtre : les 6 familles de risques existentiels chiffrées par Toby Ord, du plus au moins probable).
3. À défaut, une chronologie ordonnée d'étapes ou de jalons datés directement liés à la question du jour (ex. les prochaines échéances qui trancheront entre les 3 scénarios).
- Déclencheur : un vrai ensemble comparable (matrice, classement chiffré ou chronologie de jalons), jamais un simple paragraphe qui contient plusieurs faits juxtaposés sans structure commune.
- Plafond ET plancher : **exactement une liste par édition** dans le contexte, ni zéro ni deux. Si le sujet du jour en réclamerait une deuxième, retravailler l'angle plutôt qu'empiler les listes ; si rien ne se prête naturellement à une matrice ou une chronologie, retomber sur l'option 2 (classement chiffré) plutôt que d'en publier une édition sans liste.
- Encadrée par de la prose : une phrase d'intro juste avant, une phrase de synthèse juste après — jamais tout le contexte transformé en liste.
- CSS : classe `.list-box` (encart détaché du texte — fond `--surface`, bordure dorée, label JetBrains Mono, repère `.list-box-rank` **toujours en numéro, jamais en emoji**, voir règle emoji plus bas) — voir `docs/ARCHITECTURE.md` § « Encart liste » pour la structure HTML complète, et `archives/2026-08-08.html` pour un exemple en édition réelle. Remplace l'ancienne classe `.dek-list` (simples puces à tiret doré, sans encadré) pour toute nouvelle liste — `.dek-list` reste présent dans quelques éditions passées mais ne doit plus être utilisé pour du nouveau contenu. Ne pas en redéfinir une variante par édition ; si absente du `<style>` d'`index.html` pour une raison quelconque, la recopier telle quelle depuis l'édition de la veille (section CSS juste après `.essentiel-box`) plutôt que d'improviser une variante.

**Encart « Comprendre » — au moins un par édition depuis le 16 septembre 2026 (retour utilisateur : « plus pédagogique »), deux si le sujet est complexe.** Composant `.comprendre-box`, distinct du lexique et des `.dek` : sert à donner au lecteur **une** clé de lecture qui change sa manière de voir le sujet — un mécanisme, une distinction ou une analogie qui recontextualise l'enjeu, jamais une définition de terme (→ lexique) ni une reformulation de ce qui est déjà dit dans les `.dek`. Objectif explicite : l'effet « ah, je comprends mieux », pas un résumé de plus.

- **Choisir le focus en rédigeant le contexte, pas après coup.** Se demander « quelle est LA notion qui, une fois comprise, change la lecture du sujet ? ». Bon candidat : une distinction économique/structurelle contre-intuitive, un mécanisme caché, un biais de raisonnement répandu (ex. distinguer investissement productif et dépense défensive, pour comprendre pourquoi un budget climat ne « rapporte » jamais comme un investissement classique). Mauvais candidat : un sigle ou un terme technique isolé (→ `.lex-ref` + lexique, jamais ce composant).
- **Toujours rattacher explicitement le focus à la question du jour, jamais un aparté qui plane à côté du sujet.** Nommer dans le texte les acteurs/enjeux déjà installés par les `.dek` qui l'entourent (ex. sur une édition « banques centrales/taux » : dire explicitement que ce sont les décisions de politique monétaire qui sont en jeu, pas seulement parler de l'indicateur en vase clos) — l'encart doit se lire comme un zoom sur un fil déjà tissé, jamais comme une parenthèse autonome qu'on pourrait déplacer dans une autre édition sans rien changer.
- **Le nombre suit `sujet.complexite` (1 à 5, voir `docs/routine-brief-format.md`), jamais un choix libre.** En dessous de 3/5 : **au moins un** `.comprendre-box`, jamais 0. À partir de 3/5 : **exactement deux**, jamais moins, jamais plus. Ajusté le 16 septembre 2026 en après-midi (la version du matin forçait toujours deux, quel que soit le sujet — revu par retour utilisateur : forcer deux mécanismes distincts sur un sujet déjà simple pousse justement vers le contenu générique décrit plus bas). Ni l'un ni l'autre cas n'autorise à fabriquer un focus faible pour atteindre le compte : chercher activement, dans les faits vérifiés et le contexte, un (ou deux) mécanismes réellement distincts qui méritent d'être éclairés — presque tout sujet a un angle chiffré/structurel ET un angle acteurs/dynamique de pouvoir, ou un mécanisme court terme ET un mécanisme long terme ; creuser jusqu'à les trouver plutôt que de se limiter au premier venu. **Ce qui reste absolument interdit** (le vrai risque d'un contenu générique/creux, à éviter à tout prix) : un deuxième encart qui reformule le premier sous un angle à peine différent, une analogie plaquée qui ne s'appuie sur aucun fait vérifié du brief, ou une phrase vague sans le chiffre/l'acteur concret qui l'ancre dans le sujet du jour. Test avant de valider un focus : peut-on citer le fait/chiffre précis du brief sur lequel il s'appuie, et dirait-on que ce focus est spécifique à CE sujet plutôt qu'à n'importe quel autre du même registre ? Si non aux deux, en chercher un autre — jamais le garder par défaut pour atteindre le compte requis. S'il y en a deux, toujours au moins un `.dek` entre les deux encarts, jamais adjacents.
- **Format strict**, pour rester court et pédagogique :
  ```html
  <div class="comprendre-box">
    <span class="comprendre-label">Comprendre</span>
    <p class="comprendre-lead">{la reformulation/l'analogie centrale — 1 phrase, ≤ 30 mots}</p>
    <p class="comprendre-text">{1 paragraphe, 2 à 4 phrases courtes (une idée par phrase, jamais de phrase à tiroirs — voir Style), ≤ 70 mots, qui déroule l'analogie sur un exemple concret du sujet du jour, avec une nuance si elle est nécessaire — jamais un second paragraphe}</p>
  </div>
  ```
  Toujours cadré comme une clé de lecture, jamais asséné comme un fait absolu (« ressemble à… », jamais « est… ») — même logique que « Notre évaluation de l'impact pour la France » (étape technique, France Impact) : ne jamais laisser croire qu'une appréciation de la rédaction est une vérité objective.
- **Placement : dans le fil des `.dek`, jamais en fin de bloc.** Insérer juste après le paragraphe `.dek` qui introduit le fait qui justifie l'analogie — jamais avant le premier `.dek` (le lecteur a besoin du fait avant la clé de lecture), et jamais relégué juste avant `indicator-strip` ou le titre des scénarios : plaqué en fin de section, ça se lit comme un ajout secondaire plutôt qu'une explication qui éclaire le texte qu'on vient de lire.
- CSS `.comprendre-box`/`.comprendre-label`/`.comprendre-lead`/`.comprendre-text` déjà dans le gabarit (même recette que `.question-box` : fond `--surface`, filet doré 3px, radius 4px) — voir `docs/ARCHITECTURE.md` § « Encart Comprendre » pour l'historique, et étape technique 2 pour la règle de recopie intégrale du `<style>` (classe utilisée seulement certains jours).

**Graphique en escalier pour série historique longue — optionnel, jamais forcé, réutilisable, jamais un one-shot.** Composant `.dc-chart-box` (nom hérité de sa première utilisation, l'Horloge de l'Apocalypse — garder ce nom de classe même pour un autre sujet, la peine de le renommer par édition n'en vaut pas le risque de régression). Affiche une série numérique réelle et longue en complément d'un chiffre déjà cité dans `.indicator-strip` — jamais pour le remplacer, seulement pour lui donner une perspective historique. **Rendu automatiquement par `scripts/edition/build_html.py` depuis le 15 septembre 2026** (SVG généré côté serveur à partir de `graphique_dc_chart.serie`, voir `docs/routine-brief-format.md` pour le schéma exact) — les critères de décision et les règles ci-dessous restent la grille de jugement éditorial, seule la mécanique de rendu a changé (plus de script JS à écrire à la main).

- **Critère de déclenchement, les trois nécessaires en même temps** : (1) une source publique fiable documente l'historique complet, pas seulement le dernier chiffre ; (2) au moins 5 points réels, idéalement sur une période longue par rapport à l'âge du sujet — pas forcément une décennie si le sujet lui-même est plus récent (ex. une guerre en cours depuis 4-5 ans) ; (3) la série éclaire directement la question du jour, pas une curiosité à côté du sujet. Si un seul manque, pas de graphique — même logique que `.comprendre-box`/`.list-box` : la plupart des éditions n'en auront aucun, ne jamais en fabriquer un pour remplir un slot.
- **Systématiser l'évaluation, pas seulement quand un sujet s'y prête visiblement.** À chaque édition, une fois les 2 KPI de `.indicator-strip` choisis (étape technique, cohérence des KPI), évaluer lequel des deux (jamais les deux à la fois — un seul graphique par édition, comme pour `.list-box`/`.comprendre-box`) a le plus de chances de satisfaire les 3 critères ci-dessus, puis vérifier réellement via WebSearch/WebFetch avant de trancher. Si aucun des deux ne passe les 3 critères, ne pas insister — la plupart des éditions n'auront pas de graphique, c'est attendu, pas un échec.
- **Un sujet récent n'est pas un indicateur sans historique — ne pas confondre les deux.** Un événement d'actualité récent (crise, choc, escalade) porte très souvent sur une grandeur qui, elle, a une longue histoire publique et documentée : prix d'une matière première, taux de change, indice boursier, taux directeur, inflation, trafic maritime/aérien officiel, victimes cumulées d'un conflit, etc. « le sujet est en cours »/« sujet émergent »/« temps réel » n'est jamais à soi seul une raison valable de conclure « non » — c'est l'événement qui est récent, pas forcément l'indicateur. Pour un KPI de ce type (prix de marché, indice, taux, cumul officiel), partir du principe inverse de la prudence par défaut : présumer qu'un historique existe et le chercher activement avant d'écrire « non », plutôt que constater l'absence du chiffre du jour dans le brief et s'arrêter là.
- **`raison` doit prouver la recherche, pas seulement affirmer une conclusion.** Interdit d'écrire une justification générique du type « pas de série historique disponible » sans détail. `raison` doit citer ce qui a été effectivement vérifié : la requête ou la source consultée (ex. EIA, Investing.com, banque centrale, ONU...), la période couverte et le nombre de points réels trouvés, et lequel des 3 critères échoue précisément. Une `raison` qui ne permettrait pas de rejouer la recherche a posteriori est insuffisante.
- **Chaque point vérifié via une recherche fiable (WebSearch/WebFetch sur la source primaire), jamais depuis la mémoire du modèle.** Un chiffre historique faux dans un graphique est pire qu'un texte approximatif : il porte l'autorité visuelle d'une preuve.
- **Actif financier mesurable : graphique historique par défaut, `decision` = `"oui"` sauf impossibilité prouvée.** Si le sujet du jour porte sur un actif dont le cours ou la valeur se mesure (Bitcoin et autres cryptomonnaies, action ou indice boursier, matière première, taux de change, taux directeur, rendement obligataire, etc.), le graphique historique n'est plus un cas « si le sujet s'y prête » : c'est le comportement attendu, car le lecteur doit voir où se situe le cours dans son histoire. Le critère (3) est alors réputé satisfait, et le critère (1) se vérifie sur une source de cours publique (CoinGecko, Yahoo Finance, banque centrale, FRED, EIA...). Prendre au moins 8 points réels répartis sur la période utile (jusqu'à 10 ans pour une valeur installée, depuis la création pour un actif récent), avec des années décimales autorisées pour les points intermédiaires (ex. `2025.5`). **Pour un cours, renseigner `"style": "ligne"` dans `serie`** : l'escalier suggère un prix constant entre deux relevés, ce qui est faux pour un cours qui bouge en continu. Réserver l'escalier aux valeurs qui changent par décision (taux directeur, seuil réglementaire). Un `non` n'est acceptable que si aucune source publique ne donne l'historique ; `raison` cite alors les sources consultées.
- **Repli `graphique_chiffres` (ajouté le 4 octobre 2026, retour de l'éditeur : « toujours pas de graphiques »).** Quand `graphique_dc_chart.decision` est `non` — ce qui est presque toujours le cas, les 3 critères ci-dessus étant très exigeants — renseigner `graphique_chiffres` : un graphique en barres de 3 à 6 chiffres réels et comparables (même unité) déjà présents dans `faits_verifies`/les sources lues (une grandeur à plusieurs dates, plusieurs acteurs sur la même mesure, plusieurs pays, avant/après). Jamais un chiffre inventé ou tiré de la mémoire ; `non` seulement si moins de 3 chiffres comparables existent. Schéma exact dans `docs/routine-brief-format.md`, rendu par `build_html.py` au même emplacement que le graphique en escalier (un seul graphique par édition : l'escalier s'il existe, sinon les barres).
- **Placement : juste après `.indicator-strip`, avant la fermeture de la section d'intro.** Jamais avant — le lecteur a besoin du chiffre du jour avant sa mise en perspective historique.
- **Renseigner `graphique_dc_chart.serie` en JSON, voir `docs/routine-brief-format.md` pour le schéma exact et un exemple** (`aria_label`/`lead`/`caption`/`y_max`/`y_gridlines`/`x_axis_years`/`points`) — plus besoin d'écrire un script JS ni de copier un fichier de référence. `points` : année/valeur dans une unité fine (ex. secondes plutôt que minutes arrondies). `y_gridlines`/`x_axis_years` : un sous-ensemble choisi à la main, jamais tous les points/toutes les années si la série est longue (surcharge visuelle). `peak`/`peak_label` sur au plus un point marquant hors du dernier (ex. un record) ; `last`/`last_label` toujours sur le dernier point chronologique. Références historiques pour se donner une idée du rendu visuel final (avant l'automatisation du rendu) : `archives/2026-08-21.html`, édition « Le Grand Filtre » (Horloge de l'Apocalypse), et `archives/2026-08-24.html`, édition « Ukraine : ni paix ni victoire » (série avec un palier à cheval sur une année charnière). **CSS déjà dans le gabarit de base** (voir étape technique 2 pour la règle de recopie intégrale) — rien à y toucher, le rendu du contenu est maintenant entièrement piloté par les données.
- **Toujours une ligne en escalier (step-after), jamais une interpolation continue entre deux dates.** La valeur réelle tient jusqu'à la prochaine annonce/mesure — une diagonale entre deux points ferait croire à une évolution progressive qui n'existe pas dans la donnée source.
- Toujours ajouter la source de la série complète (pas seulement le dernier chiffre) dans `<section class="Sources">`, en plus de la source du chiffre du jour déjà citée.
- **Vérifier visuellement avant publication** (capture d'écran locale via Playwright, `executablePath: '/opt/pw-browsers/chromium'`) : risque déjà rencontré une fois de chevauchement entre le label du dernier point et une série de points serrés en fin de graphique (série qui accélère) — corrigé en augmentant l'écart vertical du label, pas en le supprimant.

`<strong>` sur les faits/chiffres clés (montants, dates charnières, acteurs déterminants), un ou deux par paragraphe, sans abuser.

**Renvoyer un terme technique au lexique avec un astérisque plutôt qu'une parenthèse.** Dès qu'un mot technique apparaît et figure (ou va figurer) au lexique final, ajouter juste après : `<a class="lex-ref" href="#lex-{slug-du-terme}" aria-label="Voir la définition dans le lexique">*</a>` (sans espace avant). Chaque entrée du lexique (`<dt>`) porte un `id="lex-{slug-du-terme}"` correspondant (slug = terme en minuscules, sans accents, espaces → tirets) — mettre un `id` sur toutes les entrées, même non référencées depuis le texte. CSS `.lex-ref` déjà dans le gabarit : ne pas le redéfinir. Exemple : « une marge opérationnelle`<a class="lex-ref" href="#lex-marge-operationnelle">*</a>` record de 29,5 % », lexique `<dt id="lex-marge-operationnelle">Marge opérationnelle</dt>`.

**Toujours terminer `<section class="lexique">` par un lien vers le glossaire général**, juste après `</dl>`, avant `</div></section>` :
```html
<a class="cross-link" href="glossaire.html">Voir tous les termes déjà expliqués → Glossaire</a>
```
CSS `.cross-link` déjà dans le gabarit.

**Renvoi vers une édition déjà publiée : plus de phrase dans le texte (changé le 7 octobre 2026).** Le renvoi est fait par un encart « Déjà abordé sur Scénario » que le code insère entre deux paragraphes à partir de `articles_connexes` (`scripts/edition/build_html.py`). Ne pas écrire en plus « un sujet similaire a déjà été traité dans nos archives : lien » dans un `.dek` : le même renvoi apparaissait deux fois. Les liens vers un suivi actif (`suivi/{sujet}.html`) restent possibles dans le texte, sous forme de clause factuelle à la troisième personne.

**Le recoupement n'a pas besoin d'être exactement le même fait — une problématique proche suffit, tant que le lien reste naturel.** Ne pas exiger une identité stricte de sujet ; à l'inverse, ne jamais forcer un lien artificiel trop lointain ou anecdotique. Test : un lecteur qui suit déjà ce sujet trouverait-il la mention pertinente et le lien utile, pas juste plaqué ?

**Dernier temps du contexte : un encart « Ce qu'on évalue »**, jamais une formule floue de conclusion type « plusieurs trajectoires sont possibles ». `<div class="stakes-box">` (même famille visuelle que `question-box`), placé **à l'intérieur de `<section class="scenarios">`, juste après `<h2 class="section-title">` et juste avant `<div class="cards">`** (pas dans `hero`) :
```html
<section class="scenarios">
  <div class="wrap">
    <p class="section-label">Favorable, stable ou dégradé</p>
    <h2 class="section-title">{reformulation}</h2>

    <div class="stakes-box">
      <span class="stakes-label">Ce qu'on évalue</span>
      <ul class="stakes-branches">
        <li data-kind="favorable"><span class="stakes-tag">Favorable</span>{ce que ce scénario veut dire, en une phrase déclarative courte}</li>
        <li data-kind="stable"><span class="stakes-tag">Stable</span>{idem, scénario stable}</li>
        <li data-kind="degrade"><span class="stakes-tag">Dégradé</span>{idem, scénario dégradé}</li>
      </ul>
    </div>

    <div class="cards">
      <!-- les 3 cartes -->
```
**Format en liste étiquetée, pas une question ouverte.** Une ancienne version enchaînait les 3 branches dans un seul `<p class="stakes-text">`, en questions (« Est-ce que... ? ») — le lien entre chaque sous-question et son scénario n'était porté que par l'ordre de lecture, invisible pour qui ne connaît pas déjà la convention. Désormais une liste, une ligne par branche, chacune ouverte par un `<span class="stakes-tag">` (le mot-repère Favorable/Stable/Dégradé, coloré comme `.kind-tag` sur les cartes) : le rapprochement entre une branche et sa carte se fait d'un coup d'œil, avant même d'atteindre les cartes. Le texte de chaque branche passe aussi en phrase déclarative simple (« L'Anses résiste et refuse... », pas « Est-ce que l'Anses résiste et refuse... ? ») — le mot-repère qui ouvre la ligne dit déjà qu'il s'agit d'une branche, la forme interrogative n'ajoutait rien. CSS (`.stakes-box`, `.stakes-label`, `.stakes-branches`, `.stakes-tag`) déjà dans le gabarit ; `.stakes-text` reste défini en CSS pour compatibilité avec les archives déjà publiées, mais ne doit plus être utilisé dans une nouvelle édition.

**Les 3 branches doivent rester dans l'ordre favorable/stable/dégradé, une par scénario, jamais une question ouverte vague.** Avant de publier, vérifier explicitement que chaque scénario (titre + `why`) répond sans ambiguïté à sa branche — si un scénario semble à côté, corriger le scénario ou la branche. **Ce texte n'est plus repris dans `feed.xml`** (retiré de la Description le 28 août, voir étape technique 8 plus bas).

**Bloc de synthèse « L'essentiel »**, après les 3 cartes (pas avant — répond une fois les scénarios lus, à la différence de `stakes-box` qui pose la question en haut) : `<div class="essentiel-box" id="essentiel">` juste après `</div>` qui ferme `div.cards`, toujours à l'intérieur de `section.scenarios` :
```html
<div class="essentiel-box" id="essentiel">
  <span class="essentiel-label">L'essentiel</span>
  <p class="essentiel-text">{Problématique}</p>
  <p class="essentiel-text">{Contexte}</p>
  <p class="essentiel-text">{Conclusion : issue la plus probable}</p>
  <p class="essentiel-text">{Signal à surveiller}</p>
  <div class="delta-france" data-kind="{positif|negatif}">
    <div class="delta-gauge">
      <svg viewBox="0 0 108 64">
        <defs>
          <linearGradient id="deltaGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" style="stop-color:var(--degrade)"/>
            <stop offset="50%" style="stop-color:var(--stable)"/>
            <stop offset="100%" style="stop-color:var(--favorable)"/>
          </linearGradient>
        </defs>
        <path class="delta-gauge-track" d="M9,58 A45,45 0 0,1 99,58" stroke="url(#deltaGrad)"/>
        <circle class="delta-gauge-marker" data-score="{score}" cx="54" cy="13" r="5"/>
      </svg>
      <div class="delta-gauge-word">{Mot}</div>
    </div>
    <p class="essentiel-text delta-text"><svg class="delta-flag" viewBox="0 0 21 15" width="16" height="11" aria-hidden="true"><rect x="0" y="0" width="7" height="15" fill="#2a4d8f"/><rect x="7" y="0" width="7" height="15" fill="#ece7da"/><rect x="14" y="0" width="7" height="15" fill="#bd6248"/></svg> <strong>Notre évaluation de l'impact pour la France : <span class="delta-word">{mot}</span>.</strong> {phrase expliquant pourquoi}</p>
  </div>
</div>
```
**Autonome, lisible seul sans avoir lu le reste de l'article** (partage, extrait...). **Un paragraphe `<p class="essentiel-text">` séparé par item, dans cet ordre — jamais tout fusionné en un seul bloc** (illisible une fois repris tel quel dans les légendes Instagram/LinkedIn/Facebook, voir plus bas) :
1. **Problématique** : la question posée, reformulée courte — pas un copier-coller de `question-text`.
2. **Contexte** : le fait chiffré clé qui motive la question, en une phrase. **Toujours nommer précisément le sujet**, jamais un nom vague qui suppose que le lecteur a déjà lu le reste (ex. jamais « la fréquentation » seul → « la fréquentation des salles de cinéma françaises »).
3. **Conclusion** : l'issue la plus probable avec son %, **en langage concret** (chiffres, conséquence réelle) — **jamais juste le mot "favorable"/"stable"/"dégradé" seul** (mauvais : « le scénario stable (45%) reste le plus probable » ; bon : « le rebond se maintient sur un rythme soutenu sans s'accélérer (45%) »).
4. **Signal à surveiller**, sur sa propre ligne, séparé de la conclusion : événement concret et vérifiable (événement daté, publication de chiffres, décision attendue — pas une généralité du type « il faudra voir »).
5. **France Impact** — voir juste en dessous.

Court et précis — l'essentiel reste un résumé, pas un second article. Ne jamais répéter mot pour mot ce qui est déjà dit dans les `why` des cartes — c'est une synthèse qui relie contexte et scénarios, pas un résumé de l'un d'eux. CSS (`.essentiel-box`, `.essentiel-label`, `.essentiel-text`, `.delta-france`, `.delta-gauge*`, `.delta-word`, `.delta-flag`) déjà dans le gabarit. Libellé « L'essentiel » volontairement neutre (pas « Conclusion ») — ne pas le changer de sa propre initiative.

**Rappel « Reste informé » compact, fusionnant notifications + newsletter dans un seul bloc à 2 actions** [structure générale, à reproduire tel quel chaque jour, même statut que la ligne `.masthead-right` décrite plus bas] — le seul bouton d'activation des notifications vivait tout en bas de page, jamais vu par la plupart des lecteurs. **Telegram volontairement exclu** de ce bloc (le mécanisme de vote ne fonctionne pas actuellement, sujets trop complexes pour ce format — le lien reste seulement dans le bloc `.share-block` du bas). Point d'entrée juste après `</div>` qui ferme `.essentiel-box` (toujours à l'intérieur de `section.scenarios`, avant la fermeture de `div.wrap`/`section`) :
```html
<div class="follow-inline">
  <p class="follow-inline-text">Ne rate pas la prochaine édition :</p>
  <div class="follow-inline-actions">
    <button type="button" class="onesignal-subscribe-btn btn-outline"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 10.5a6 6 0 0 1 12 0c0 3.2 1 4.7 1.5 5.3H4.5C5 15.2 6 13.7 6 10.5Z"/><path d="M10.3 18.5a1.8 1.8 0 0 0 3.4 0"/></svg> <span class="btn-label">Activer les notifications</span></button>
    <a class="btn-outline" href="newsletter.html"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="5.5" width="17" height="13" rx="1.5"/><path d="M4.5 7 12 12.5 19.5 7"/></svg> Newsletter</a>
  </div>
</div>
```
**Sur `archives/{date}.html`, le lien newsletter devient `../newsletter.html`** (chemin relatif au sous-dossier, comme tous les autres liens vers des pages racine dans une archive) — ne pas recopier `href="newsletter.html"` tel quel depuis `index.html`. **Texte `.follow-inline-text` toujours identique, jamais réécrit par édition** (« Ne rate pas la prochaine édition : », reformulé en impératif le 27 août 2026 — depuis « Reste informé de la prochaine édition : » — ticket CTA newsletter rapide et sans coût du backlog produit) — un texte qui varierait casserait la reconnaissance visuelle d'un bloc générique. Le bouton du bas de page (`#notifications`) garde son `id="onesignal-subscribe-btn"` **en plus de** la classe `onesignal-subscribe-btn` désormais partagée par les boutons notifications — ne pas retirer cet `id`, ne pas en ajouter un second identique sur le bloc compact (un seul `id` par page, la classe suffit pour le script). CSS `.follow-inline`/`.follow-inline-text`/`.follow-inline-actions` déjà dans le gabarit (voir étape technique 2 pour la règle de recopie intégrale). Le script OneSignal en bas de page boucle déjà sur tous les éléments `.onesignal-subscribe-btn` trouvés — rien à adapter dans le JS d'une édition à l'autre, seulement recopier le bloc HTML ci-dessus au bon endroit. Le lien newsletter est un simple `<a>`, aucun JS associé.

**France Impact — indice de sens pondéré pour la France, dernier paragraphe de « L'essentiel ».** Calcul : `score = Σ (probabilité du scénario × valeur France de ce scénario)`, valeur = **+1 si ce scénario est bon pour la France, −1 sinon — jamais 0** (les 3 probabilités sont déjà écrites dans les cartes juste au-dessus, aucune nouvelle recherche ; ce qui détermine +1 ou −1 pour chaque scénario est expliqué juste en dessous). **Jamais de mot "neutre"** — toujours un sens (positif/négatif), avec une intensité selon l'ampleur : `|score| < 0,50` → léger, `0,50 à 0,80` → assez, `≥ 0,80` → très (ex. « léger négatif », « assez positif », « très négatif »). **Seuils resserrés le 20 août** (anciens seuils 0,30/0,50 : « très » ressortait presque tous les jours, ce qui videait le mot de son pouvoir discriminant) — réservé aux cas vraiment extrêmes. **Ne jamais retoucher rétroactivement les mots déjà publiés dans une édition passée** (même logique que `docs/tags.md` § Historique) — seules les éditions à partir du 20 août appliquent la nouvelle échelle. Le chiffre brut n'est jamais montré au lecteur, seuls le mot et la jauge le sont. La phrase qui suit le mot **explique toujours le pourquoi**, en citant les probabilités clés (pas juste répéter le mot) — voir `archives/2026-08-12.html` pour un exemple réel. `data-score="{score}"` sur `.delta-gauge-marker` = le score brut avec le signe (ex. `-0.15`).

**La valeur France (+1/−1) de chaque scénario est un jugement indépendant, jamais déduit automatiquement de sa nature (favorable/stable/dégradé).** Ce sont deux questions différentes : la nature du scénario dit *où va la situation* à partir d'aujourd'hui (elle s'améliore, ne bouge pas, ou empire) ; la valeur France dit *si l'état qui en résulte est bon ou mauvais pour la France*. Elles coïncident la plupart du temps (un scénario favorable améliore en général les choses pour la France, un dégradé les empire), **sauf pour "stable" quand le point de départ est déjà dégradé** : un statu quo qui maintient un coût déjà là (prix élevés, accès restreint, activité au ralenti...) sans l'aggraver davantage n'est pas neutre pour la France, c'est **toujours −1** — juste pas pire qu'hier. Toujours évaluer la valeur France d'un scénario par rapport à une **référence normale/pré-crise réelle**, jamais seulement par rapport à la situation d'aujourd'hui (déjà dégradée sur un sujet de crise en cours, ce qui rendrait "pas pire qu'aujourd'hui" trompeusement neutre). **Corrigé le 17 août** (le scénario stable du sujet Ormuz classait à tort sa `.france-line` "Neutre pour la France" alors que son propre texte disait "facture énergétique élevée" — aurait dû être −1, pas 0).

**Le mot apparaît à deux endroits, volontairement** : en petit sous la jauge (`{Mot}` dans `.delta-gauge-word`, repère visuel rapide) **et** coloré dans la phrase (`<span class="delta-word">{mot}</span>`). `data-kind="positif|negatif"` sur `.delta-france` (jamais "neutre", même contrainte que partout ailleurs pour ce champ) colore automatiquement le `<span>` en `--favorable` (vert) ou `--degrade` (rouge). **`.delta-gauge-word` ne doit jamais déborder de la boîte de la jauge (108px)** — plusieurs essais ratés avant ce format (légende flottante qui collait au texte, offset négatif qui débordait pire) : la boîte `.delta-gauge` réserve désormais 78px de hauteur (64px pour l'arc + place pour le mot juste en dessous, wrap naturel sur 2 lignes si besoin, jamais `nowrap`).

**Toujours cadrer comme une évaluation, jamais comme un fait.** Retour utilisateur explicite : rien ne doit laisser croire que "léger négatif" est une vérité objective plutôt qu'une appréciation pondérée de la rédaction. D'où le "Notre évaluation de l'impact pour la France :" en toutes lettres dans la phrase (page + feed), et la légende "Notre évaluation" affichée entre les étoiles et le mot sur l'image (voir `scripts/social/generate_instagram_image.py`, `build_delta_badge()`). Ne jamais raccourcir cette formulation en un simple "France Impact : {mot}." qui pourrait se lire comme un fait établi.

**Portée du chiffre — jamais un classement ou une mesure d'importance.** France Impact compare valablement le sens et l'ampleur pondérés entre sujets (deux scores proches = deux sujets qui penchent pareil, dans la même mesure) — mais ne mesure jamais l'enjeu réel d'un sujet (un −0,15 sur un dossier économique n'est pas « aussi grave » qu'un −0,15 sur un conflit géopolitique). Ne jamais construire de classement, de « pire score du mois » ou de comparaison d'importance à partir de ce seul chiffre.

**`.france-line` de chaque carte doit porter l'attribut `data-france-impact="favorable|degrade"`** — deux valeurs seulement, jamais "stable" (voir la règle juste au-dessus : chaque scénario est jugé bon ou pas bon pour la France indépendamment de sa propre nature, jamais neutre) — en plus du texte déjà écrit, pour que France Impact se calcule à partir d'un attribut fiable plutôt que de reparser le texte libre de la phrase France (qui varie beaucoup d'une édition à l'autre).

**Même texte repris dans `feed.xml`, mais découpé en paragraphes** : une fois « L'essentiel » rédigé, ajouter dans l'`<item>` du jour, juste après `<category>`, avant `<enclosure>` :
```html
<source url="{lien de l'édition du jour}">{Problématique}

{Contexte}

{Conclusion}

{Signal à surveiller}

Notre évaluation de l'impact pour la France : {mot}. {phrase expliquant pourquoi}</source>
```
`<source>` est une vraie balise RSS 2.0 (détournée ici, avec son `url` obligatoire) — jamais une balise inventée, jamais de nouvelle balise ajoutée pour France Impact (même `<source>`, structure du flux inchangée). Texte brut, sans `<strong>` ni balisage HTML — **mais avec de vrais doubles retours à la ligne entre chaque paragraphe** (comme ci-dessus), pas un seul bloc continu : c'est ce texte qui alimente `{{4.source.title}}` sur les légendes Instagram/LinkedIn/Facebook (voir `docs/ARCHITECTURE.md`), illisible en un seul bloc sur ces formats.

**Ne pas confondre avec « Ce qu'on évalue » (`.stakes-branches`, ex-`.stakes-text`) : `<source>` est réservé à « L'essentiel » et rien d'autre.** Erreur déjà commise une fois : « Ce qu'on évalue » copié dans `<source>` à la place de « L'essentiel » — vérifier que les deux textes ne sont jamais permutés. `<source>` alimente directement `{{4.source.title}}` sur les légendes Instagram/LinkedIn/Facebook (voir `docs/ARCHITECTURE.md`) : une confusion ici se propage silencieusement à tous ces canaux. **« Ce qu'on évalue » ne va nulle part dans `feed.xml`**, uniquement sur le site.

Ajouter à la fin les indicateurs clés déjà touchés par ce sujet et leur niveau actuel (prix, indice boursier, taux...), quand la donnée existe et est trouvable.

### Étape 4 — Trois scénarios
Structure fixe, ordre identique à chaque édition : 1) Favorable (la situation s'améliore/se résout plutôt bien) ; 2) Stable (statu quo, sans amélioration ni aggravation nette, coût possible) ; 3) Dégradé (la situation s'aggrave nettement).

Nom court résumant le mécanisme central (ce qui se passe concrètement, pas une ambiance), compréhensible en un coup d'œil. **Jamais d'emoji** (voir `docs/ARCHITECTURE.md` pour la règle complète). Le code couleur du scénario (pastille `.kind-tag`, voir étape technique) suffit à distinguer les 3 cartes en un coup d'œil, l'emoji n'apportait rien de plus.

**Titre toujours littéral, jamais une image qui laisse deviner.** La règle de « la taxe cale » (voir Style, plus haut) s'appliquait déjà aux formules isolées ; elle devient le test systématique pour les 3 titres de scénario, les plus courts de l'édition et donc les plus exposés. Isolé du reste de la carte (c'est exactement ce qui se passe dans `<category>` du flux/newsletter et dans le résumé `archives/fragments/`), un titre doit dire en une phrase, sans ambiguïté, **qui fait quoi et avec quel résultat** — jamais une ambiance ou une image qu'il faut décoder après coup.

Écarter systématiquement :
- **Les métaphores de guerre/nature/lieu qui ne décrivent rien littéralement** — mauvais : « Le front s'enterre pour l'hiver », « L'hiver de tous les dangers », « Le bruit de fond s'installe » ; bon : « Les combats se figent jusqu'au printemps », « Une nouvelle vague de sanctions est votée », « La tension reste diffuse, sans nouvelle escalade ».
- **Les portes/ouvertures figurées sans dire ce qu'elles représentent** — mauvais : « La porte reste entrouverte », « Les blockbusters forcent la porte » ; bon : « Les négociations reprennent, sans accord », « Les grosses sorties dominent malgré la concurrence ».
- **Les idiomes tronqués ou à moitié expliqués** — mauvais : « [Le dossier] sort de l'ornière », « Une opération passe entre les mailles » ; bon : « Un compromis de financement débloque le dossier », « Un contrôle laisse passer une opération malgré les nouvelles règles ».
- **La personnification d'un objet abstrait** — mauvais : « La loi patiente », « Le mystère reste entier » ; bon : « Le vote de la loi est reporté sans date », « Aucun élément ne permet de trancher ».

Test avant de valider : si un lecteur qui découvre le sujet ne lisait que ce titre, seul, pourrait-il dire en une phrase ce qui se passe concrètement ? Si la réponse demande de deviner un sens caché ou de connaître déjà le contexte, reformuler en direct — quitte à perdre en effet de style, jamais en clarté. Ne pas confondre avec un titre plat sans relief : un verbe d'action concret et un résultat net (« Un compromis débloque le dossier », « Les taux repartent à la hausse ») reste vivant sans être une image.

Pour chaque scénario : indicateurs concrets réellement touchés, avec estimation chiffrée de l'évolution (fourchette en %, pas juste une direction), calibrée sur le niveau actuel réel et des précédents comparables réels — si aucun précédent fiable, le dire plutôt qu'inventer un chiffre. Toujours préciser qu'il s'agit d'ordres de grandeur indicatifs, pas des prévisions garanties (voir factorisation en footnote, étape technique).

Traduction concrète côté France (impact quotidien : prix, pouvoir d'achat, emploi...) et synthèse en une phrase (**bon / pas bon pour la France — jamais "neutre"**, jamais un conseil d'action) dans `.france-line`, avec l'attribut `data-france-impact="favorable|degrade"` correspondant, **jugé indépendamment de la nature du scénario** (favorable/stable/dégradé ne se traduit pas mécaniquement en favorable/stable/degrade côté France — voir étape 3 pour la règle complète et l'exemple du 17 août).

**Repère visuel favorable/défavorable sur `.france-line`** (pro et discret, mais voyant rapidement). Deux éléments, tous deux pilotés automatiquement par `data-france-impact` (aucune classe CSS supplémentaire à choisir à la main) :
- Un filet de couleur à gauche du bloc (`border-left`, `--favorable` vert ou `--degrade` rouge/terracotta — jamais `--accent`, qui reste la couleur du scénario lui-même, un axe différent).
- Une flèche colorée dans la phrase, à la place du `→` générique : remplacer par `<span class="evo-arrow is-up">↑</span>` (favorable) ou `<span class="evo-arrow is-down">↓</span>` (degrade) — réutilise telles quelles les classes déjà définies pour les indicateurs chiffrés (`is-up`/`is-down`/`is-flat`, voir étape technique), pas de nouvelle classe ni d'emoji (cohérent avec le refus des emoji sur les scénarios, 14 août).

Exemple (favorable) :
```html
<div class="france-line" data-france-impact="favorable">
  <span class="field-label">Concrètement en France</span>
  {phrase descriptive}. <span class="evo-arrow is-up">↑</span> Plutôt favorable pour la France.
</div>
```
Même structure pour `degrade`, avec `is-down`/`↓`/« Plutôt défavorable pour la France. ». CSS ajoutée une fois dans le gabarit (`.france-line[data-france-impact="favorable"]{ border-left-color: var(--favorable); }` / idem `degrade`) — rien à toucher édition après édition, seul l'attribut + la flèche changent selon le jugement du jour.

**Lisibilité des `why`, de « Ce qu'on évalue », de « L'essentiel » et de `.comprendre-text`.** Ces blocs sont ceux que le lecteur presse (il saute souvent le contexte pour aller droit aux cartes) ou lit isolément pour sa clé de lecture (`.comprendre-box`, justement censé simplifier) : ils doivent donc rester lisibles d'une seule traite, sans effort de reconstruction.

- **Une idée par phrase, jamais de phrase à tiroirs.** Bannir la construction qui empile déclencheur + option A + option B + plusieurs conséquences dans la même phrase avec tirets et parenthèses imbriquées. Découper en phrases courtes qui suivent l'ordre chronologique ou logique, plutôt que de tout comprimer en un seul bloc. Mauvais : « L'impasse se confirme officiellement, les nouvelles sanctions entrent en vigueur, et l'un des deux camps franchit le seuil — une frappe américaine, ou une attaque iranienne — le détroit se ferme, le trafic tombe à zéro et le baril dépasse 100 dollars. » Bon : « Aucun accord n'est trouvé. Les sanctions entrent en vigueur. Puis l'un des deux camps passe à l'acte. Le détroit se ferme presque entièrement. Le trafic tombe proche de zéro. Le baril dépasse 100 dollars. »
- **Deux acteurs nommés maximum par scénario.** Au-delà, remplacer par leur fonction ou leur camp (« Washington », « Téhéran », « les deux camps », « les médiateurs ») plutôt que d'accumuler les noms propres — un lecteur qui découvre le sujet dans les cartes seules ne doit pas avoir à retenir 5-6 noms.
- **Une seule citation directe par scénario**, jamais 2-3 empilées — et jamais la même citation répétée dans le contexte (dek) et dans une carte : choisir où elle sert le mieux.
- **`<strong>` sur un seul fait clé par phrase**, pas deux ou trois — sinon plus rien ne ressort visuellement.
- **Le 1ᵉʳ paragraphe `why` répond à une seule question : qu'est-ce qui se passe concrètement dans ce scénario ?** — pas un résumé condensé de toute l'actualité de la semaine qui a mené jusque-là (ça, c'est le rôle du contexte/dek). **Le 2ᵉ paragraphe (comparaison) ne doit jamais redire les faits ou citations déjà donnés dans le 1ᵉʳ** — juste trancher entre les 3 scénarios avec un argument neuf.
- **« Ce qu'on évalue » (`.stakes-branches`, format complet plus haut dans l'étape 3) : chaque branche est une phrase déclarative courte**, jamais une phrase à rallonge avec points-virgules et incises. Mauvais : « L'Anses refuse la dérogation, sous X, par Z ; ou l'accorde, avec Y ; ou l'étend — D — jusqu'à E. » Bon, une ligne par branche : « L'Anses refuse, ou limite fortement, la dérogation. » / « Elle l'accorde exactement comme prévu par la loi. » / « La dérogation s'étend au-delà du périmètre initial. » (Format en liste étiquetée — voir Étape 3 — plutôt que l'ancien format en 3 phrases interrogatives dans un unique `<p>`.)
- **« L'essentiel » : même règle qu'ailleurs sur les phrases à tiroirs**, en particulier le paragraphe Contexte et la phrase France Impact, les deux plus longs et les plus à risque de surcharge.

### Étape 5 — Documentation finale
Pour chaque scénario : coefficient de probabilité en % (somme des trois = 100 %) avec mot-repère (0-25 % peu probable, 26-50 % probable, 51-75 % assez probable, 76-100 % très probable) ; explication argumentée répondant à trois questions : qu'est-ce qui le rend plus probable, qu'est-ce qui le rend moins probable/fragile, pourquoi plus ou moins réaliste que les deux autres (comparaison explicite).

Lexique final : mots/sigles/noms pouvant ne pas être connus, définis en une phrase simple chacun, sans redoublonner ce qui est déjà expliqué dans le texte. **Chaque terme du lexique doit apparaître explicitement dans le texte de l'édition.**

### Étape 6 — Publication et archivage
`index.html` = toujours l'édition du jour uniquement. `archives/AAAA-MM-JJ.html` = copie figée définitivement. `archives.html` = liste de toutes les éditions, la plus récente en tête, avec résumé dépliable des 3 scénarios (étape technique 6).

### Style

**Règle d'or — tout doit se comprendre dès la première lecture, par quelqu'un qui ne connaît pas le sujet** (ajoutée le
4 octobre 2026, demande de l'éditeur : « ça doit être super pédagogique, facile à comprendre »). Avant d'envoyer, vérifier sur
ta propre rédaction :
1. Chaque sigle, institution, terme technique ou expression de spécialiste est expliqué en quelques mots dès son premier emploi
   (ex. « le Top 14, le championnat français de rugby »), sans renvoyer le lecteur à un autre endroit pour comprendre la phrase.
2. Une idée par phrase ; aucune phrase ne dépasse environ 25 mots.
3. Chaque scénario est annoncé par une phrase simple qui dit ce qui se passe (« Premier scénario : … »), avant son détail.
4. Les mots abstraits (« dynamique », « enjeux », « paradigme », « gouvernance », « trajectoire », « écosystème ») sont remplacés par
   ce qu'ils désignent concrètement.
5. Dans chaque grande partie, au moins une comparaison ou un exemple concret proche du quotidien quand les faits le permettent
   (jamais inventé).

Public 15-35 ans en priorité sans exclure personne : phrases directes, comparaisons concrètes et proches du quotidien, aucun jargon jeune artificiel. Vocabulaire simple, ton pédagogique, phrases courtes, une idée par phrase. Rigueur factuelle identique quel que soit l'âge du lecteur.

**Pédagogique veut dire simple dans la forme, pas pauvre dans le fond.** Simplifier la syntaxe et le vocabulaire, jamais la substance : un vrai mécanisme, une vraie catégorie ou un vrai terme technique (renvoyé au lexique) apprend quelque chose au lecteur ; une paraphrase édulcorée qui l'évite pour "faire simple" ne lui apprend rien. Quand un mot technique porte une idée réelle, le garder et l'expliquer via le lexique plutôt que le supprimer ou le remplacer par une formule vague. Une bonne clé de lecture situe le fait du jour dans une catégorie ou un mécanisme plus large, avec un second exemple comparable quand ça aide à généraliser l'idée, plutôt que de rester isolée sur le seul cas du jour. Exemple : nommer explicitement la catégorie économique en jeu (« valeur refuge », renvoyée au lexique) et citer le bitcoin comme second exemple du même principe — actifs indépendants des dettes d'État — au lieu de rester une explication isolée sur le seul cas de l'or ; les phrases, elles, restent courtes et les mots courants (voir règle juste en dessous sur les tournures artificielles).

**Éviter les tournures qui sonnent artificielles/« IA ».** Deux pièges fréquents :
- **Affirmation suivie d'une négation abrupte dans la phrase d'après** (« X sert de Y pour Z... Ce n'est plus vrai : [fait]. ») — lu comme incohérent, l'air de se contredire soi-même à quelques mots d'écart. Préférer une structure concessive directe en une seule respiration : « D'ordinaire, [mécanisme] : [conséquence attendue]. Mais le {date}, [fait qui change la donne]. »
- **Durcir une source nuancée en claim absolu.** Si la source dit « incomplet »/« moins clair », ne pas l'écrire « ne suffit plus »/« est cassé » — rester au niveau de certitude réel de la source, jamais plus fort ni plus dramatique qu'elle.
- Mauvais : « Le brut sert de boussole pour anticiper l'inflation, car les marges de raffinage restent stables. Ce n'est plus vrai : [fait]. » Bon : « D'ordinaire, les marges de raffinage bougent peu : suivre le brut suffit à peu près à projeter l'inflation à venir. Mais le 17 août, [fait]. »
- Relire chaque encart/paragraphe à voix haute une fois rédigé : si une phrase sonne comme un rebondissement artificiel plutôt qu'une explication qui coule, la reformuler avant de publier.

**Français naturel partout, pas seulement sur ces deux pièges.** Le test de la lecture à voix haute ci-dessus s'applique à toute phrase de l'édition, pas seulement aux encarts Comprendre — et pas seulement aux deux cas déjà listés. Symptômes fréquents à repérer et corriger avant publication :
- **Subordonnée enchâssée au milieu d'une phrase plutôt qu'un ordre naturel.** Mauvais : « Le fait que, malgré les tensions déjà documentées plus haut, aucune décision n'ait encore été prise reste préoccupant. » Bon : « Aucune décision n'a encore été prise, malgré les tensions déjà documentées plus haut. » Si une phrase a besoin d'une deuxième lecture pour être suivie, la couper en deux ou la réordonner.
- **Connecteurs lourds empilés** (« de fait », « en effet », « par ailleurs », « il convient de noter que ») qui alourdissent sans ajouter de sens — un connecteur simple (« donc », « mais », « et », ou rien du tout) suffit presque toujours.
- **Formulation en creux/double négation là où l'affirmation directe est plus claire.** Mauvais : « Ce n'est pas sans incidence sur les prix. » Bon : « Ça pèse sur les prix. »
- Question à se poser sur chaque phrase qui semble un peu raide : *je dirais ça comme ça, à voix haute, dans une conversation normale ?* Si non, reformuler — même exigence que pour les titres de scénario (étape 4) et le reste du style éditorial.

**Toute image ou analogie doit rester vérifiable point par point, jamais une formule qui sonne pédagogique sans rien expliquer.** Une comparaison n'est utile que si chacun de ses termes correspond à un fait réel du sujet du jour — pas seulement à une sonorité qui a l'air d'expliquer. **Test avant publication : si on retire l'image, reste-t-il une phrase factuelle et vérifiable en dessous ?** Si non, l'image décore, elle n'explique rien — la retravailler ou la retirer plutôt que la publier telle quelle. Cette exigence vaut partout où une comparaison apparaît (`.dek`, `why`, lexique), pas seulement dans `.comprendre-box` — mais c'est là qu'elle compte le plus, puisque tout l'encart n'existe que pour clarifier.

**La règle « une idée par phrase, jamais de phrase à tiroirs » (voir Lisibilité, étape 4) s'applique aussi à `.comprendre-text`.** Exemple : « Une obligation d'État n'est qu'une promesse de remboursement, dans une monnaie que ce même État peut en théorie dévaluer en empruntant toujours plus. » — juste sur le fond, mais deux idées (ce qu'est une obligation ; le risque de dévaluation) imbriquées dans une seule phrase à subordonnée, qui oblige le lecteur à la dérouler avant de comprendre. Corrigé en deux phrases séparées : « Une obligation d'État, c'est une promesse de remboursement. Mais cette promesse est payée dans une monnaie que l'État contrôle lui-même : il peut l'affaiblir en empruntant encore plus. » Même mécanisme expliqué, une phrase par idée — voir le format `.comprendre-text` mis à jour (Encart Comprendre) : 2 à 4 phrases courtes plutôt que 2-3 phrases plus longues, si ça sert la clarté, toujours ≤ 70 mots.

## INSTRUCTIONS TECHNIQUES DE PUBLICATION

1. Déterminer la date et le jour de la semaine à Paris (`TZ=Europe/Paris date`). En déduire le registre (grille étape 1). Vérifier que l'édition du jour n'a pas déjà été publiée sur `main` : si c'est le cas, s'arrêter là.
2. Lire `index.html` actuel : gabarit de design exact à reproduire. Ne jamais changer le CSS ni la structure HTML générale — seulement le contenu texte et les valeurs. **Recopier le bloc `<style>` en entier, classe par classe, sans jamais filtrer sur ce qui sert au contenu du jour** — plusieurs classes (`.list-box`, `.comprendre-box`, `.dc-chart-box`, `.intro-banner*`, `.follow-inline*`, `.masthead-right`/`.masthead-notif-btn`, la règle 3 colonnes de `.cards`...) ne sont utilisées que certains jours, mais doivent rester dans le CSS tous les jours. Un jour sans liste avait fait disparaître `.dek-list` du `<style>` (recopié uniquement ce qui semblait utilisé ce jour-là) : si un diff du `<style>` entre l'ancien et le nouveau `index.html` montre une classe en moins, c'est un signal d'alerte, jamais une simplification bienvenue. **L'ancienne bande `.top-updates` (boutons "Sujet révisé" / "Récap de la semaine" en pleine largeur juste sous la nav) a été supprimée le 29 août — ne plus jamais la reproduire.** Retour utilisateur : ces deux liens ne méritaient pas leur propre bande, ils ont rejoint la ligne `.masthead-right` (voir juste en dessous).

   **Ne jamais ajouter de menu déroulant "Archives"** (bouton `.topnav-archives` + panneau à 7 liens) — projet abandonné, brièvement réappliqué par erreur le 1ᵉʳ septembre puis retiré le jour même. Le lien `Archives` de `nav.topnav` reste un simple `<a href="archives.html">Archives</a>` (icône + texte, comme les autres liens de cette nav). Si l'envie d'un point d'entrée vers les pages thématiques revient, proposer une nouvelle piste plutôt que de réutiliser ce patron.

   **Ligne `.masthead-right`, à droite du `.brand` logo [structure générale à reproduire telle quelle]** — regroupe, dans l'ordre, la cloche notifications (ajoutée le 21 août, 3e point d'entrée vers l'abonnement OneSignal, avec le rappel compact après "L'essentiel" et le bloc dédié en bas de page), le bouton impression, un séparateur vertical `.masthead-divider` (purement visuel, `aria-hidden`, ajouté le 29 août), les liens "Sujet révisé", "Récap de la semaine" (ex-`.top-updates`, voir ci-dessus) et "Revue de presse" (ajouté le 4 septembre, voir juste en dessous), un second `.masthead-divider`, puis le lien "Tableau de bord" (ajouté le 3 septembre) — tous en icône seule, cercle 32px bordure or (`.masthead-notif-btn`), pour que toute la ligne tienne sur une seule ligne y compris en mobile :
   ```html
   <div class="masthead-right">
     <button type="button" class="onesignal-subscribe-btn masthead-notif-btn" aria-label="Activer les notifications" title="Activer les notifications"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 10.5a6 6 0 0 1 12 0c0 3.2 1 4.7 1.5 5.3H4.5C5 15.2 6 13.7 6 10.5Z"/><path d="M10.3 18.5a1.8 1.8 0 0 0 3.4 0"/></svg></button>
     <button type="button" id="print-page" class="masthead-notif-btn" aria-label="Imprimer en 1 page" title="Imprimer en 1 page"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6.5 9V4.5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1V9"/><rect x="4.5" y="9" width="15" height="7" rx="1.3"/><path d="M7 14h10v5.5a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V14Z"/></svg></button>
     <span class="masthead-divider" aria-hidden="true"></span>
     <a class="masthead-notif-btn" href="archives.html?tag=revise" aria-label="Sujet révisé" title="Sujet révisé"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 12a8 8 0 0 1 13.7-5.7L20 8"/><path d="M20 4v4h-4"/><path d="M20 12a8 8 0 0 1-13.7 5.7L4 16"/><path d="M4 20v-4h4"/></svg></a>
     <a class="masthead-notif-btn" href="hebdo/{date}.html" aria-label="Récap de la semaine" title="Récap de la semaine"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15" rx="2"/><line x1="3.5" y1="9.5" x2="20.5" y2="9.5"/><line x1="8" y1="3" x2="8" y2="7"/><line x1="16" y1="3" x2="16" y2="7"/></svg></a>
     <a class="masthead-notif-btn" href="sources.html" aria-label="Revue de presse" title="Revue de presse"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="5.5" width="13" height="14" rx="1.5"/><path d="M16.5 8.5h2.5a1.5 1.5 0 0 1 1.5 1.5v9a1.5 1.5 0 0 1-1.5 1.5h-13"/><line x1="7" y1="9.5" x2="13" y2="9.5"/><line x1="7" y1="13" x2="13" y2="13"/><line x1="7" y1="16.5" x2="11" y2="16.5"/></svg></a>
     <span class="masthead-divider" aria-hidden="true"></span>
     <a class="masthead-notif-btn" href="dashboard.html" aria-label="Accès privé" title="Accès privé"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></a>
   </div>
   ```
   **Tous en icône seule, jamais de texte ni de `.btn-label`** — le retour d'état de l'abonnement notifications passe par l'attribut `title` (voir `onesignalSetLabel`) ; les liens "Sujet révisé"/"Récap de la semaine"/"Revue de presse" gardent leur texte uniquement en `title`/`aria-label` (accessibilité + tooltip au survol). Le lien "Sujet révisé" pointe toujours vers `archives.html?tag=revise` (filtre générique, toujours à jour tout seul — ne jamais le changer). Le lien "Récap de la semaine" pointe vers le dernier `hebdo/{date}.html` publié : sa mise à jour est un geste séparé, pas une tâche de la routine quotidienne — recopier tel quel, ne jamais le recalculer ni le deviner. **Le lien "Revue de presse" pointe toujours vers `sources.html`** (page unique qui grandit d'un jour à l'autre, jamais un fichier par jour — voir étape technique dédiée plus bas pour l'alimenter) : recopier tel quel, jamais de date dans l'URL. CSS `.masthead-right`/`.masthead-notif-btn`/`.masthead-divider` déjà dans le gabarit (voir étape technique 2 pour la règle de recopie intégrale).

   **Lien "Accès privé" vers le dashboard** (icône cadenas, `aria-label`/`title` = « Accès privé » — jamais une icône de statistiques, déjà essayée et jugée ambiguë). Pointe vers `dashboard.html` (page interne protégée par un code d'accès — voir `docs/routine-audience-prompt.md` étape 3bis et `docs/BACKLOG.md`, entrée « Dashboard de pilotage interne »). `cursor: pointer` déjà hérité de `.masthead-notif-btn`, rien à ajouter côté CSS. **Ce lien rend `dashboard.html` accessible en un clic depuis n'importe quelle édition** — seul le code d'accès protège encore le contenu (décision assumée, pas une régression à corriger). `href="dashboard.html"` en toutes lettres (jamais un lien direct vers `en/` ou une archive) : recopier tel quel, comme le reste de `.masthead-right`.

   **Sujet révisé — automatique dès qu'une page de suivi existe, aucune saisie manuelle dans le cas courant.** Quand la routine de détection (`docs/routine-detection-prompt.md`) ajoute une nouvelle version à `suivi/{sujet}.html`, `scripts/seo/generate_archives_table.py` la détecte tout seul à la prochaine régénération hebdomadaire (via le `.origin-link` de la page de suivi, qui pointe vers l'archive d'origine) et met à jour la ligne correspondante d'`archives.html` avec **les chiffres de la dernière version** — « Notre scénario » (pourcentages) et « Impact France » (espérance recalculée avec ces pourcentages à jour) reflètent donc toujours la dernière évaluation, jamais les chiffres figés de l'édition d'origine. Un badge « Révisé » (lien vers la page de suivi) apparaît automatiquement, et le lien "Sujet révisé" du nav (`archives.html?tag=revise`) filtre sur ces lignes. **Rien à faire à la main dans ce cas.**

   Fallback : `<meta name="revised-on" content="{AAAA-MM-JJ}">` dans le `<head>` de l'archive, pour une révision mineure qui ne justifie pas une page de suivi dédiée (le badge apparaît, mais sans mise à jour des chiffres puisqu'il n'y a pas de nouvelle version à lire).

   **Bouton de bascule de langue (`.masthead-lang-btn`) — CSS dans le gabarit, mais bouton ajouté seulement par la routine EN, jamais par cette routine.** La classe CSS `.masthead-lang-btn` (juste après `.masthead-notif-btn` dans le `<style>`) fait partie du gabarit à recopier comme le reste du `<style>` — mais **ne jamais ajouter le lien `<a class="masthead-lang-btn">` lui-même dans `.masthead-right` depuis cette routine** : au moment où cette routine publie `index.html`, la traduction anglaise du jour n'existe pas encore (elle est produite après, voir étape 13 plus bas), donc aucune cible valide vers laquelle pointer. C'est la routine EN (`docs/routine-en-prompt.md`) qui ajoute ce bouton rétroactivement sur `index.html` et `archives/{AAAA-MM-JJ}.html`, une fois la traduction publiée — jamais cette routine-ci. Quand il est présent, il vient en tout premier enfant de `.masthead-right`, avant la cloche notifications.

   **Repositionnement de l'édition dans `.brand`, ajouté le 28 août [structure générale, même statut que `.masthead-right`].** `.brand` passe en deux lignes : la première (`.brand-row`) porte logo + wordmark ; la seconde porte `.edition`, hors de `.masthead-right` (qui ne contient que des boutons icône) :
   ```html
   <div class="brand">
     <div class="brand-row">
       <img class="brand-mark" src="assets/logo.svg" alt="">
       <div class="wordmark">Scéna<span>rio</span></div>
     </div>
     <div class="edition">{Édition}</div>
   </div>
   ```
   Repose sur toutes les pages du site (pas seulement `index.html`) — présent dans le `.masthead` partagé par `archives.html`, `glossaire.html`, `le-projet.html`, les pages `suivi/`, `hebdo/`, etc. (les pages sans édition n'ont simplement pas le second enfant `.edition`). **Ne jamais ajouter d'accroche texte (`.brand-tagline`) à droite du wordmark** — essayée puis retirée le même jour (trop discrète), remplacée par le bandeau d'accueil ci-dessous, bien plus visible.

   **Bandeau d'accueil premier passage (`.intro-banner`)** [structure générale — un premier visiteur qui atterrit directement sur l'édition du jour, cas le plus fréquent puisque `index.html` sert à la fois d'accueil et d'article, n'a aucun repère pour comprendre ce qu'est Scénario]. Juste après `</nav>`, avant la section suivante (plus de bande `.top-updates` intercalée entre les deux — voir plus haut) :
   ```html
   <div class="intro-banner" id="intro-banner" hidden>
     <div class="wrap intro-banner-inner">
       <button type="button" class="intro-banner-close" id="intro-banner-close" aria-label="Fermer ce message">
         <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M5 5L19 19M19 5L5 19"/></svg>
       </button>
       <div class="intro-banner-body">
         <img class="intro-banner-icon" src="assets/logo.svg" alt="" aria-hidden="true">
         <div>
           <p class="intro-banner-lead">L'actu, oui. Et après ?</p>
           <p class="intro-banner-text">Chaque jour, un sujet qui compte, décortiqué en trois scénarios chiffrés, avec une probabilité pour chacun. Jamais figée : elle évolue si la situation change.</p>
         </div>
       </div>
     </div>
   </div>
   ```
   **Icône du logo (le tronc qui se sépare en 3 flèches favorable/stable/dégradé) plutôt que les libellés écrits en toutes lettres** — un essai avec 3 pastilles « Favorable/Stable/Dégradé » a été retiré le même jour (déjà dit une ligne plus bas par les vraies cartes de l'article). Ne jamais reformuler le texte du bandeau d'une édition à l'autre — fixe, comme la ligne `.masthead-right`.

   **Visible une seule fois par navigateur, jamais revu ensuite** (localStorage, clé `scenario_intro_seen`, partagée par tout le site — vu une fois sur n'importe quelle page, jamais revu sur les autres). Rendu masqué par défaut côté HTML (attribut `hidden`) pour ne jamais clignoter chez un lecteur qui revient (cas majoritaire) ; ce script, déjà dans le gabarit, doit être présent avant `</body>` sur chaque page qui a le bandeau :
   ```html
   <script>
     (function(){
       var KEY = "scenario_intro_seen";
       var banner = document.getElementById("intro-banner");
       if (!banner) return;
       try {
         if (!localStorage.getItem(KEY)) {
           banner.hidden = false;
           localStorage.setItem(KEY, "1");
         }
       } catch (e) {}
       var closeBtn = document.getElementById("intro-banner-close");
       if (closeBtn) {
         closeBtn.addEventListener("click", function(){ banner.hidden = true; });
       }
     })();
   </script>
   ```
   CSS `.intro-banner*` déjà dans le gabarit — icône masquée sous 480px (`@media (max-width: 480px)`), faute de place sur mobile. Présent sur `index.html`, `archives.html` et chaque `archives/{AAAA-MM-JJ}.html` — pas sur `glossaire.html`/`le-projet.html`/`suivi/`/`hebdo/` (volontairement limité à `archives.html` et aux archives individuelles). Une nouvelle édition copie ce bloc tel quel depuis `index.html` de la veille, sans y toucher (voir étape technique 2 pour la règle de recopie intégrale du `<style>`).

   **Dégradé de bord sur `nav.topnav` (`nav.topnav::after`), ajouté le 21 août** — la nav défile horizontalement sur mobile (plus d'items que l'écran n'en affiche, ex. "Newsletter") sans scrollbar visible (`scrollbar-width: none`), donc rien ne signalait qu'il y avait plus à voir. CSS uniquement, aucune balise HTML à reproduire — fait déjà partie du bloc `<style>` recopié intégralement.

   **Section `#nous-suivre` (« Nous suivre »)** — les 6 boutons `.follow-btn` gardent icône + nom court (« X », « Bluesky », « LinkedIn », « Facebook », « Instagram », « Telegram », sans le préfixe « Sur » pour rester compact), en pilule (padding réduit à `8px 16px`, `font-size: 0.74rem`), `flex-wrap` autorisé — 2-3 boutons par ligne selon la largeur plutôt qu'une seule ligne forcée, la lisibilité prime sur le nombre de lignes. Ordre inchangé (X, Bluesky, LinkedIn, Facebook, Instagram), Telegram ajouté en dernier. Même composant `.follow-btn` que sur les autres pages du site (`glossaire.html`, `contact.html`...) — cohérence de nom conservée. CSS `.follow-btn` déjà dans le gabarit ; recopier le bloc `<style>` intégralement comme d'habitude.

   **Cartes de scénarios en 3 colonnes sur desktop** (trois cartes empilées en pleine largeur créaient trop de scroll). Règle `@media screen and (min-width: 860px)` qui fait passer `.cards` en ligne (`flex-direction: row`). **La rangée reste dans les 920px du `.wrap` ambiant** (colonnes ~280px, jamais de breakout élargi — un essai à 1320px via `calc(50% - 50vw)` cassait l'alignement avec les boîtes juste en dessous, qui restent à 920px). Chaque `.card` repasse en layout colonne interne dans ce cas (tête centrée au-dessus du corps, même motif que le fallback mobile `@media (max-width: 720px)` juste au-dessus) — et le titre `h3` de chaque carte réserve systématiquement la hauteur de 2 lignes (`min-height: 3.1em`, centré verticalement) car les 3 titres n'ont jamais la même longueur d'un jour à l'autre : sans cette réservation, la carte au titre le plus long décale son `card-body` par rapport aux deux autres, cassant l'alignement horizontal de la rangée. **Sous 860px, rien ne change** : cartes empilées comme avant — cette règle ne touche donc jamais l'expérience mobile, qui reste la référence. **Scopée à `screen` explicitement** pour ne jamais interagir avec `@media print` plus bas, qui garde son propre layout de carte compact (testé, `.card`/`.cards` gardent leurs valeurs par défaut — `row`/`column` respectivement — à l'impression quelle que soit la largeur d'écran). CSS déjà dans le gabarit (voir étape technique 2) — ne jamais le simplifier ou le retirer en pensant que « 3 colonnes » serait une régression, c'est le format voulu.

   **Bloc « Reste connecté » unique en bas de page** — les trois anciennes sections (`.share-block` « En plus »/vote Telegram, `.share-block#nous-suivre`/réseaux, `.share-block#notifications`) sont fusionnées en une seule `<section class="share-block" id="nous-suivre">` intitulée « Reste connecté » : le paragraphe d'intro du vote Telegram, **puis une seconde phrase courte « Retrouve-nous aussi sur tous nos réseaux : »** (fait le lien avec la rangée de boutons juste en dessous, qui couvre toutes les plateformes et pas seulement Telegram), puis la rangée des 6 boutons `.follow-btn` (X/Bluesky/LinkedIn/Facebook/Instagram/Telegram), puis une seconde rangée `.share-row` avec le bouton notifications (`id="onesignal-subscribe-btn"` conservé, ne jamais le retirer — voir règle OneSignal plus haut) et le lien Buy Me a Coffee (ces deux derniers boutons restent auto-explicatifs par leur propre libellé, pas besoin d'une phrase d'intro supplémentaire). **`id="nous-suivre"` reste sur cette section** (le lien `#nous-suivre` du nav en haut de page pointe dessus) — ne jamais le renommer. Reproduire cette structure fusionnée telle quelle chaque jour, ne plus revenir aux 3 sections séparées ni retirer la phrase de transition du 29 août.
3. Construire la nouvelle édition en remplissant ce gabarit : édition (date en toutes lettres + numéro = précédente + 1), **eyebrow = `{Jour}, {registre}` uniquement** (ex. « Lundi, géopolitique »), **jamais de clause d'accroche du type « · Depuis que... »** — l'accroche du sujet vit déjà dans le h1 et la question posée, la répéter dans l'eyebrow n'ajoute rien. **Jamais de registre du lendemain ni de lien "Voir toutes les éditions" en bas de page** (doublon avec "Archives" déjà dans la nav). h1 (court et percutant), `<div class="question-box">` juste après le h1 (span.question-label "La question posée" + p.question-text avec la question du jour, **jamais de ❓ devant** — le label "La question posée" identifie déjà le bloc, voir règle emoji ci-dessous), **kicker `<p class="section-label">Les faits</p>` juste après `question-box`, avant le premier `.dek`** — balisage volontairement léger, une seule fois en tête du récit factuel, jamais répété à chaque `.dek` ni dupliqué autour de `.comprendre-box` (déjà signalé par son propre label « Comprendre ») ou des cartes (déjà signalées par `p.section-label` « Favorable, stable ou dégradé » et l'ancre `#scenarios` du sommaire) — réutilise la classe `.section-label` déjà stylée, aucune CSS nouvelle, paragraphes `.dek` (4-6 courts, `<strong>` sur faits clés), `indicator-strip` (2-3 indicateurs chiffrés, dans `section.hero` — voir cohérence des KPI plus bas), bandeau scénarios dans `<section class="scenarios">` (`p.section-label` = « Favorable, stable ou dégradé » ; `h2.section-title` = reformulation courte et pédagogique de la question), `<div class="stakes-box">` juste avant `div.cards`, les 3 cartes `.card[data-kind=favorable|stable|degrade]` complètes (jauge `data-pct` + nombre cohérents, mot-repère, titre sans emoji (voir étape 4), `why` avec comparaison explicite, indicateurs **en liste à puces** `<ul><li>` — voir cohérence des KPI plus bas —, ligne France avec synthèse), section lexique (dt/dd), puis — avant le footer, même traitement visuel que « Petit lexique », jamais noyée dans le footer — une `<section class="sources">` :
```html
<section class="sources">
  <div class="wrap">
    <p class="section-label">Pour aller plus loin</p>
    <h2 class="section-title">Sources</h2>
    <ul class="sources-list">
      <li><a href="URL" target="_blank" rel="noopener noreferrer">Nom du média — Titre ou sujet de l'article ↗</a></li>
      <!-- 2 à 4 liens -->
    </ul>
    <p style="margin-top:16px"><a href="sources.html#{AAAA-MM-JJ}" style="color:var(--gold);text-decoration:none">Voir aussi la revue de presse du jour →</a></p>
  </div>
</section>
```
2 à 4 liens vers les sources principales **effectivement consultées** — jamais une source non consultée. CSS `.sources-list` déjà dans le gabarit. **Libellé « Pour aller plus loin »**, jamais « Pour vérifier par vous-même ».

**Lien "Voir aussi la revue de presse du jour".** Toujours ajouté, même si aucun article n'a encore été noté dans `sources-log.json` ce jour-là (dans ce cas, le lien atterrit simplement en haut de `sources.html`, sans rien de cassé — même logique que le lien "Récap de la semaine" qui pointe toujours vers une cible fixe sans vérification préalable). `{AAAA-MM-JJ}` = la date du jour, format identique à l'ancre `id="{date}"` posée par `scripts/seo/generate_sources_page.py` sur chaque jour de `sources.html` — jamais une autre date, jamais sans l'ancre `#`. Recopier tel quel chaque jour, aucune logique supplémentaire requise.

**Cohérence des KPI entre `indicator-strip` et les 3 cartes.** Choisir 2 (jamais plus de 3) KPI fixes pendant la rédaction, réutilisés identiques dans les 3 cartes — jamais un indicateur propre à une seule carte (un fait notable qui ne rentre dans aucun KPI commun va dans `why`, jamais dans "Indicateurs touchés"). Ces mêmes 2-3 KPI apparaissent aussi dans `indicator-strip` en haut (avec valeur de référence/année de base) — pas des chiffres différents ou une variante : un seul tableau de bord qui évolue. **Toujours chiffrés, jamais une tendance qualitative seule** (ex. `"42 %"`, jamais `"en baisse continue"`) — voir `docs/routine-redaction-prompt.md` § `indicators` pour la règle complète et la validation automatique qui en découle depuis le 28 septembre 2026.

Format des indicateurs dans les cartes — pattern visuel `.evo-current`/`.evo-arrow`/`.evo-prev` (déjà construit pour les pages de suivi, `suivi/_gabarit.html`) plutôt qu'une phrase :
```html
<li>
  <span class="field-name">{Nom du KPI}</span>
  <span class="evo-current">{valeur projetée par ce scénario}</span> <span class="evo-arrow is-up|is-down|is-flat">↑|↓|→</span> <span class="evo-prev">(vs {valeur de référence} en {année de base})</span>
</li>
```
`is-up` si supérieure à la référence, `is-down` si inférieure, `is-flat` si sensiblement la même. CSS déjà dans le gabarit.

**Ne jamais répéter "Ordres de grandeur indicatifs, pas des prévisions garanties." dans chaque carte.** Chaque `<ul>` "Indicateurs touchés" ne contient que les 2 (jamais plus de 3) `<li>` de KPI au format `.evo-*` ci-dessus, rien d'autre. Le disclaimer est **factorisé une seule fois**, juste après `</div>` qui ferme `.cards` et juste avant `.essentiel-box` :
```html
<p class="indicators-note">Ordres de grandeur indicatifs pour les 3 scénarios ci-dessus, estimés avec l'information disponible à la publication et réévalués si la situation change — jamais des prévisions garanties. <a href="le-projet.html">En savoir plus sur notre méthode →</a></p>
```
(archive : `../le-projet.html`). Jamais de mention de l'IA dans cette phrase. CSS `.indicators-note` déjà dans le gabarit.

**Clarifier « probabilité à l'instant T ».** Phrase étendue pour rendre explicite, au niveau de l'édition elle-même (pas seulement dans `le-projet.html`), que les probabilités reflètent l'information disponible à la publication et sont vouées à être réévaluées — pas une prédiction figée. `le-projet.html` (section « Une probabilité, ça se réévalue ») porte déjà cette idée en détail ; cette phrase courte en est le rappel visible directement sous les 3 scénarios, à chaque édition.

**Scinder le paragraphe `why` de chaque carte en 2** : toujours exactement 2 `<p class="why">` consécutifs — 1) le récit du scénario (faits, chiffres, `<strong>`) ; 2) une phrase courte séparée avec la comparaison de probabilité explicite aux deux autres scénarios (« C'est plus probable que X parce que… mais moins probable que Y car… »), au moins une partie en `<strong>`. CSS `.card .why + .why` déjà dans le gabarit.

**Sommaire ancré**, juste après `share-inline` et avant `question-box`, bloc fixe à 3 ancres, jamais de contenu variable :
```html
<nav class="toc" aria-label="Sommaire de l'édition">
  <a href="#scenarios">Scénarios</a>
  <a href="#essentiel">L'essentiel</a>
  <a href="#lexique">Référence</a>
</nav>
```
Ajouter l'`id` correspondant sur : `<section class="scenarios" id="scenarios">`, `<div class="essentiel-box" id="essentiel">` (l'`id` va directement sur ce bloc), `<section class="lexique" id="lexique">`. CSS `.toc` déjà dans le gabarit ; défilement fluide déjà géré globalement.

3bis. **Mettre à jour les balises `<head>` avec le contenu du jour — jamais laisser le tagline générique.** Remplacer dans le `<head>` :
- `<title>{h1 du jour} — Scénario</title>`
- `<meta name="description" content="{la question posée, sans son emoji}">`
- `<meta property="og:type" content="article">` (pas `website`)
- `<meta property="og:title" content="{h1 du jour} — Scénario">`
- `<meta property="og:description" content="{la question posée, sans son emoji}">`
- `<meta name="twitter:title" content="{h1 du jour} — Scénario">`
- `<meta name="twitter:description" content="{la question posée, sans son emoji}">`
- `<meta property="article:published_time" content="{AAAA-MM-JJ}T{heure réelle du push}+02:00">` (heure réelle, jamais une valeur figée)

Ne jamais réécrire une nouvelle phrase pour la description : reprendre exactement la question posée de l'étape 2, sans l'emoji. **`og:image`/`og:image:width`/`og:image:height`/`og:image:alt`/`twitter:image` : image générique par défaut à ce stade** (`https://lesscenarios.fr/assets/social/og-image-v2.png`, `2508`/`1412`, alt « Scénario — trois scénarios chiffrés pour chaque actualité : favorable, stable, dégradé. ») — remplacées après coup par l'étape technique 8 (« Image Pexels ») si une photo est retenue, jamais avant. `og:url` reste `https://lesscenarios.fr/` sur `index.html`, devient `https://lesscenarios.fr/archives/{AAAA-MM-JJ}.html` une fois copié dans l'archive (étape 5). `<meta property="article:author" content="Scénario">` déjà présent, reste identique tous les jours : ne pas y toucher, juste vérifier qu'il est bien recopié.

**`<link rel="canonical">`** — placé juste après `<title>`. Suit la même règle de valeur qu'`og:url` : `<link rel="canonical" href="https://lesscenarios.fr/archives/{AAAA-MM-JJ}.html">` (pointe déjà vers l'archive permanente, **même sur `index.html`** — pas `https://lesscenarios.fr/` — puisque le contenu de l'accueil n'est qu'un miroir temporaire de cette archive-là, jamais une page distincte à faire indexer séparément), inchangé une fois copié dans l'archive (déjà auto-référent). Présent sur toutes les pages statiques du site sauf `bienvenue.html`/`confirmez-votre-email.html` (déjà `noindex`, un canonical n'y sert à rien).

**Longueur de `<meta name="description">`/`og:description`/`twitter:description`/JSON-LD `description` : viser ≤ 155-160 caractères.** Google tronque au-delà, souvent en plein milieu d'une phrase. La question posée complète (`.question-text` dans le corps de la page) **ne change jamais** et garde toute sa précision — seule la copie dans les balises meta/JSON-LD peut être raccourcie si elle dépasse cette longueur, en coupant à une frontière naturelle (comme la règle de troncature de la catégorie `chiffre` dans `docs/routine-pub-prompt.md`) plutôt qu'en reformulant le sens. Vérifier la longueur avant de valider l'étape 3bis ; si > 160 caractères, raccourcir uniquement les 4 champs meta/JSON-LD, jamais `.question-text`.

**Données structurées `NewsArticle` (JSON-LD)**, pour l'éligibilité Google Actualités. Juste avant `<link rel="preconnect" href="https://fonts.googleapis.com">` :
```html
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "NewsArticle",
  "mainEntityOfPage": { "@type": "WebPage", "@id": "{og:url de la page}" },
  "headline": "{h1 du jour, sans le suffixe « — Scénario »}",
  "description": "{la question posée, sans son emoji — même phrase que meta description}",
  "image": ["https://lesscenarios.fr/assets/social/og-image-v2.png"],
  "datePublished": "{même valeur que article:published_time}",
  "dateModified": "{même valeur que article:published_time}",
  "inLanguage": "fr-FR",
  "author": { "@type": "Organization", "name": "Scénario", "url": "https://lesscenarios.fr/le-projet.html", "sameAs": ["https://www.linkedin.com/company/136694258/"] },
  "publisher": {
    "@type": "Organization",
    "name": "Scénario",
    "logo": { "@type": "ImageObject", "url": "https://lesscenarios.fr/assets/logo-512.png", "width": 512, "height": 512 }
  }
}
</script>
```
`mainEntityOfPage.@id` suit la même règle que `og:url`. `author`/`publisher` ne changent jamais. `image` suit la même règle conditionnelle que `og:image` (générique par défaut, remplacé par l'étape 8 si photo retenue).

**Ne jamais mettre `author` en `Person` nommée** (avec `jobTitle`/`sameAs` LinkedIn personnel) ni de byline visible sous `.edition` — testé puis retiré (risque de s'identifier publiquement). Le nom reste mentionné uniquement dans `le-projet.html` (section « Qui fait Scénario »), sans lien externe.

**`sameAs` sur `author` (Organization), à la place** : pointe vers la **page LinkedIn de l'entreprise** (`https://www.linkedin.com/company/136694258/`, déjà publique et déjà liée depuis `le-projet.html`) — donne à Google un signal de légitimité (Organization vérifiable) sans exposer de personne nommée. Ne change jamais, identique FR/EN, pas de paramètre de tracking dans l'URL.

4. Écraser `index.html` avec la nouvelle édition.
5. Copier dans `archives/AAAA-MM-JJ.html`, adapter tous les liens relatifs d'un niveau, même patron que les fichiers déjà présents.
6. **Générer la vignette d'archive avant de construire l'entrée** :
```bash
python3 scripts/social/generate_archive_thumbnail.py --date {AAAA-MM-JJ} --registre {registre}
```
Choisit automatiquement `assets/social/topic-images/{AAAA-MM-JJ}.jpg` si l'étape « Image du sujet » plus haut en a retenu une, sinon retombe sur la photo pré-validée du registre dans `assets/social/pub-photos/` (voir docstring du script) — jamais de nouvelle recherche, jamais de logo générique. Écrit `assets/social/archive-thumbs/{AAAA-MM-JJ}.jpg` (carré 144px, quelques Ko). Committer ce fichier avec le reste de l'édition.

**`archives.html` n'est plus édité manuellement** — il est auto-généré via `scripts/seo/generate_archives_table.py`.
Chaque jour, après avoir créé l'article du jour, **ajouter la balise domaine** dans le `<head>` :
```html
<meta name="domain" content="{slug}">
```
où `{slug}` est l'un des 6 domaines : `economie-entreprises`, `politique-institutions`, `international`, `sciences-environnement`, `tech-numerique`, `culture-divertissement` (voir `docs/tags.md` pour la définition complète de chaque domaine).

**Résultat** : `archives.html` est régénéré automatiquement **chaque jour, à l'étape 7ter ci-dessous** — l'édition du jour doit y apparaître le jour même, jamais après un délai. [Avant le 10 septembre 2026, cette régénération n'avait lieu qu'une fois par semaine (voir l'ancienne note dans « Pages thématiques et table d'archives » ci-dessous, qui ne couvre plus que `themes/*.html`) ; retour utilisateur explicite : un lecteur qui consulte `archives.html` le jour de publication doit y trouver l'édition du jour, pas seulement une entrée vieille de plusieurs jours.] Peuplé du titre, domaine, scénario le plus probable (+ %) et impact France de chaque édition des 39 derniers articles. Le tableau reste à jour tant que les domaines metadata sont correctement renseignés. Pas de saisie manuelle d'entrée d'archive.

**Colonne « Impact France » — espérance pondérée, pas le jugement du scénario le plus probable.** Chacun des 3 scénarios porte son propre `data-france-impact` (favorable/stable/degrade), **indépendant de son "kind"** — le scénario "stable" peut très bien être jugé "degrade" côté France (voir étape 4 plus haut). Se limiter au jugement du seul scénario le plus probable jetait ce signal. La colonne affiche donc une **espérance** : `Σ (pourcentage_i / 100 × valeur_i)`, avec favorable=+1, stable=0, degrade=−1 — un score continu dans [-1, 1].

Barème officiel (7 niveaux symétriques), défini une seule fois dans `FRANCE_ESPERANCE_SCALE` (`scripts/seo/generate_archives_table.py`) — **source unique** : si ce barème change, le modifier là-bas et reporter le changement ici, jamais l'inverse. Mêmes mots-repères que la probabilité des scénarios (étape 5 : peu probable / probable / assez probable / très probable) pour rester cohérent dans tout le site.

| Espérance | Label |
|---|---|
| ≥ 0.8 | Très favorable |
| ≥ 0.4 | Assez favorable |
| ≥ 0.15 | Plutôt favorable |
| entre -0.15 et 0.15 | Neutre |
| ≤ -0.15 | Plutôt défavorable |
| ≤ -0.4 | Assez défavorable |
| ≤ -0.8 | Très défavorable |

Entièrement calculé par le script à partir des `data-france-impact` déjà posés étape 4 — **aucune saisie ni terme à choisir à la main** dans la routine quotidienne.

**Domaine principal, jamais plusieurs** — si le sujet recoupe plusieurs domaines, choisir le domaine **dominant** (l'angle de l'édition du jour). Lire `docs/tags.md` pour les critères de classement (ex. sujet à cheval géopolitique/économie : regarde le rapport de force vs. l'indicateur chiffré).

Pour l'assignation des tags thématiques (qui serviront à la navigation par pages thématiques) : lire `docs/tags.md`, réutiliser les tags existants chaque fois que possible — n'en créer un nouveau qu'en dernier recours, et l'ajouter aussitôt à `docs/tags.md`.

**Le bloc dépliable des 3 scénarios va dans `archives/fragments/{AAAA-MM-JJ}.html`** (chargé par le JS d'`archives.html` au clic sur "Scénarios"), pas dans `archives.html` lui-même :
```html
<div class="scenario-grid">
  <div class="scenario-mini" data-kind="favorable">
    <p class="scenario-mini-title"><span class="scenario-mini-arrow" aria-hidden="true">↑</span> <span class="scenario-mini-pct">{X}%</span> {titre du scénario favorable, sans emoji}</p>
    <p class="scenario-mini-text">{1 à 2 phrases résumant l'idée du scénario}</p>
  </div>
  <div class="scenario-mini" data-kind="stable">
    <p class="scenario-mini-title"><span class="scenario-mini-arrow" aria-hidden="true">→</span> <span class="scenario-mini-pct">{X}%</span> {titre du scénario stable, sans emoji}</p>
    <p class="scenario-mini-text">{1 à 2 phrases résumant l'idée du scénario}</p>
  </div>
  <div class="scenario-mini" data-kind="degrade">
    <p class="scenario-mini-title"><span class="scenario-mini-arrow" aria-hidden="true">↓</span> <span class="scenario-mini-pct">{X}%</span> {titre du scénario dégradé, sans emoji}</p>
    <p class="scenario-mini-text">{1 à 2 phrases résumant l'idée du scénario}</p>
  </div>
</div>
```
Chaque `{X}%` reprend exactement le `gauge-num` déjà calculé, jamais une nouvelle estimation. Le titre (hors flèche/%) reprend le même `<h3>` que la carte du jour, **sans son emoji** — la flèche colorée (`data-kind`) le remplace systématiquement. `scenario-mini-text` : reformulation condensée en 1-2 phrases courtes de l'idée centrale du `why`, pas les comparaisons de probabilité ni un copier-coller. Ne jamais supprimer ni modifier les entrées déjà présentes.

6bis. Ajouter une ligne pour l'édition du jour dans `docs/sujets-a-suivre.md`, section « Journal des sujets publiés », tout en haut :
```markdown
- {JJ.MM.AAAA} — [{h1 du jour}](../archives/{AAAA-MM-JJ}.html)
```
Simple journal, pas une évaluation — ne rien écrire de plus. Ne jamais toucher aux autres sections (« Suivis actifs »).

6ter. Reporter chaque terme du lexique du jour dans `glossaire.html` — purement mécanique. Pour chaque `<dt id="lex-{slug}">` de l'édition : s'il existe déjà dans `glossaire.html`, ne rien faire (garder son premier lien source). Sinon, l'ajouter dans `<dl class="lex-list" id="lex-list">`, à la bonne place alphabétique (insensible accents/majuscules) :
```html
<div class="lex-entry" id="lex-{slug}">
  <dt class="lex-term">{Terme}</dt>
  <dd class="lex-def">{la même définition que dans l'édition du jour, mot pour mot}</dd>
  <div class="lex-meta">
    <span class="lex-domain">{Domaine}</span>
    <a class="lex-source" href="archives/{AAAA-MM-JJ}.html">Vu dans : {h1 du jour} →</a>
  </div>
</div>
```
`{Domaine}` = colonne « Domaine » de `docs/tags.md` pour le(s) tag(s) thématique(s) (pas le tag de registre) — un `<span>` par domaine distinct si plusieurs. Jamais un domaine hors de cette liste fermée.

7. Mettre à jour `sitemap.xml` : nouvelle entrée `<url>` pour l'archive du jour (`<lastmod>` = date du jour, `changefreq: never`, `priority: 0.6`), mettre à jour `<lastmod>` de `https://lesscenarios.fr/` et `archives.html`. Si 6ter a ajouté un terme à `glossaire.html`, mettre aussi à jour son `<lastmod>`. Ne jamais supprimer les entrées existantes.

7bis. **Mettre à jour `sitemap-news.xml`** (pour l'indexation Google Actualités). Contrairement à `sitemap.xml` (toutes les éditions, jamais purgé), **`sitemap-news.xml` ne garde que les articles des dernières 48h** — c'est la spécification officielle du protocole Google News sitemap, pas une convention du site. Chaque jour :
    - Ajouter une entrée `<url>` pour l'archive du jour, avec l'URL canonique (`archives/{AAAA-MM-JJ}.html`, jamais `index.html`) :
      ```xml
      <url>
        <loc>https://lesscenarios.fr/archives/{AAAA-MM-JJ}.html</loc>
        <news:news>
          <news:publication>
            <news:name>Scénario</news:name>
            <news:language>fr</news:language>
          </news:publication>
          <news:publication_date>{AAAA-MM-JJ}T06:30:00+02:00</news:publication_date>
          <news:title>{h1 du jour}</news:title>
        </news:news>
      </url>
      ```
    - **Retirer toute entrée dont `news:publication_date` a plus de 48h** — à la différence de `sitemap.xml`, ici la purge est la règle, pas l'exception. En pratique le fichier ne garde donc que 2 entrées la plupart des jours (aujourd'hui + hier).
    - `{h1 du jour}` = le même texte que `headline` dans le JSON-LD `NewsArticle` de l'archive concernée, jamais reformulé.
    - **Cette étape ne gère que l'entrée `fr`** [note ajoutée le 3 septembre 2026] — l'entrée anglaise du jour (`news:language>en`) est ajoutée séparément par `docs/routine-en-prompt.md`, étape 6ter, qui tourne après celle-ci (la traduction n'existe pas encore à ce stade) : ne jamais essayer de l'anticiper ici.
    - Le fichier ne concerne que l'édition française quotidienne — pas les `hebdo/`, `suivi/`, ni les pages EN (`docs/routine-en-prompt.md` a son propre besoin le cas échéant, non couvert ici).

7ter. **Régénérer `archives.html`, chaque jour — geste quotidien depuis le 10 septembre 2026** [avant cette date, ce geste était hebdomadaire, voir l'historique dans « Pages thématiques » ci-dessous ; changé sur retour utilisateur explicite : l'édition du jour doit apparaître dans `archives.html` le jour même, pas après un délai]. Depuis la racine :
```bash
python3 scripts/seo/generate_archives_table.py
```
Committer `archives.html` (regénéré complètement à chaque run, contient la table complète de tous les articles) avec le reste de l'édition du jour, jamais dans un commit séparé — un correctif de suivi (`suivi/{sujet}.html`) publié le même jour par `docs/routine-detection-prompt.md` est capté par ce même run, aucun geste supplémentaire à faire pour ça. **Ne jamais éditer `archives.html` à la main.**

**Pages thématiques — geste hebdomadaire, reste une étape distincte de cette routine quotidienne** (site statique : chaque étape en plus coûte cher à maintenir tous les jours ; `archives.html` est sorti de ce compromis le 10 septembre 2026, `themes/*.html` y reste — un décalage de quelques jours entre une édition taguée et son apparition sur `themes/*.html` n'a aucun effet visible, ni pour un lecteur ni pour Google, contrairement à l'archive générale). Une fois par semaine environ (ou avant une pause), depuis la racine :
```bash
python3 scripts/seo/generate_theme_pages.py
```
Puis committer les fichiers `themes/*.html` que `git status` montre comme modifiés (souvent 1 ou 2 des 6, pas les 6 à chaque fois — le script ne réécrit que les pages dont la liste d'articles a changé). **Ne jamais éditer `themes/*.html` à la main.** Si un nouveau tag thématique rejoint un des 6 domaines couverts (voir `docs/tags.md`), mettre à jour la table `TAG_TO_DOMAIN` dans `scripts/seo/map_domains.py` et `scripts/seo/add_domain_metadata.py`.

8. Mettre à jour `feed.xml` : nouvel `<item>` en haut (avant les précédents, jamais supprimés) :
```xml
<item>
  <title>{h1 du jour}</title>
  <link>https://lesscenarios.fr/archives/{AAAA-MM-JJ}.html</link>
  <guid isPermaLink="false">scenario-{AAAA-MM-JJ}</guid>
  <pubDate>{heure réelle au moment de cette étape, format RFC-822}</pubDate>
  <comments>{accroche + question du jour}</comments>
  <category>🟢 {titre court scénario favorable}","🔵 {titre court scénario stable}","🔴 {titre court scénario dégradé}</category>
  <description><![CDATA[<img src="https://lesscenarios.fr/assets/social/instagram/{AAAA-MM-JJ}.png" alt="{h1 du jour}" style="max-width:100%;width:100%;height:auto;"><br><br>La question posée : {accroche + question du jour}<br><br>Les faits : {Contexte — 2e paragraphe de L'essentiel, mot pour mot}<br><br>Les 3 scénarios :<br>🟢 {scénario 1}<br>🔵 {scénario 2}<br>🔴 {scénario 3}<br><br>Lequel est le plus probable ? 👉 <a href="{lien archive du jour}">Lire les 3 prévisions chiffrées sur le site</a> — c'est gratuit (~{X} min de lecture).<br><br>Envie de voter avant de connaître les vraies probabilités ? Rejoins le canal Telegram : <a href="https://t.me/scenario_fr">t.me/scenario_fr</a><br><br>Une question, une remarque ? Réponds directement à cet email, on te lit.]]></description>
</item>
```
Texte spécifique à l'email, pas un copier-coller de la légende Instagram : jamais « lien en bio » (n'a de sens que sur Instagram), jamais de hashtags (aucune fonction dans un email).

`<pubDate>` = heure réelle à laquelle cette étape est exécutée, jamais une heure fixe. `{X}` (temps de lecture) doit être calculé, jamais estimé — même méthode que le site (200 mots/min, arrondi, min 1 min) :
```bash
grep -oP '(?<=<p class="dek">).*?(?=</p>)|(?<=<p class="why">).*?(?=</p>)|(?<=<dd>).*?(?=</dd>)' archives/{AAAA-MM-JJ}.html | sed 's/<[^>]*>//g' | wc -w
```
Diviser par 200, arrondir, jamais en dessous de 1.

`<comments>` = uniquement `{accroche + question du jour}` en texte brut, rien d'autre.

**Description structurée en 3 blocs étiquetés — Question / Faits / Scénarios** (même logique que le kicker `.section-label` « Les faits » sur le site, étape technique 3 plus haut, appliquée ici à l'email). Trois lignes labellisées, dans cet ordre, chacune précédée d'un double `<br>` :
1. **« La question posée : »** + `{accroche + question du jour}` — même texte que `<comments>`, reprise mot pour mot.
2. **« Les faits : »** + le **2ᵉ paragraphe de L'essentiel** (Contexte, le fait chiffré clé), repris **mot pour mot** — jamais `.stakes-text` (« Ce qu'on évalue »), retiré de la Description à cette date : redondant avec la question qui précède et les 3 scénarios qui suivent, un fait concret est plus utile ici qu'une reformulation en 3 sous-questions.
3. **« Les 3 scénarios :»** suivi d'un `<br>` simple puis des 3 titres, chacun précédé de son émoji couleur (🟢/🔵/🔴, même code que `<category>`) — remplace les 3 lignes nues sans repère visuel utilisées jusque-là.

Ne pas réécrire ces trois libellés d'une édition à l'autre : toujours exactement « La question posée : », « Les faits : », « Les 3 scénarios : ».

`<category>` : titres courts des 3 scénarios séparés par `","` (pas `|`), toujours favorable/stable/dégradé dans cet ordre, code couleur 🟢/🔵/🔴. **Une seule balise `<category>`, pas trois** (Make ne récupère qu'une occurrence). Reprendre les titres `<h3>` sans emoji propre, raccourcis si besoin. **Chaque option doit se comprendre seule avec seulement les infos déjà données dans le teaser** (`<comments>`) — jamais un mot/raccourci qui suppose d'avoir lu l'article complet ; si une option du `<category>` repose sur un mot qui n'apparaît pas dans le teaser, la reformuler en clair.

Toujours un vrai lien cliquable dans le CDATA (jamais juste du texte ni « lien en bio »). Toujours la mention Telegram avant l'invitation à répondre. Toujours terminer par l'invitation à répondre (reply-to Buttondown surveillé, une réponse directe fonctionne).

**Image en tête de la description, ajoutée le 11 août.** Toujours une balise `<img>` en tout premier élément du CDATA, pointant vers la même URL que l'`<enclosure>` de l'`<item>` (`https://lesscenarios.fr/assets/social/instagram/{AAAA-MM-JJ}.png` — l'image Instagram, générée plus loin à l'étape suivante, mais son URL est prévisible dès maintenant puisque le nom de fichier suit toujours ce même format). Le champ `<enclosure>` seul ne suffit pas pour l'afficher dans la newsletter Buttondown (testé le 11 août : le champ `item.enclosure` existe bien côté template Buttondown, mais l'éditeur du corps d'email n'interprète pas de balises HTML tapées à la main — seul le HTML déjà présent dans `<description>` est rendu, comme les `<br>` existants). Mettre cette balise `<img>` en tête du CDATA (avant l'accroche), jamais ailleurs.

**Retours à la ligne en HTML, pas en texte brut** — un `\n` seul ne produit aucun retour visuel dans le CDATA (interprété comme HTML par Buttondown). `<br><br>` entre paragraphes, `<br>` simple entre les 3 lignes de scénarios.

**Image du sujet — Pexels par défaut (essai avant l'image générée).** Une fois `archives/{AAAA-MM-JJ}.html` écrit, tenter une vraie photo libre de droits avant de retomber sur le visuel généré. **Pexels reste seul actif par défaut** (Pixabay testé en remplacement un temps : résultats décevants, stock clicheté, biais vers du contenu hors-sujet sur des requêtes génériques). Pixabay reste dormant (code fonctionnel, `--source pixabay`), **pas de bascule automatique vers Pixabay en cas d'échec Pexels** — voir ci-dessous le repli retenu à la place.
1. Construire 1 à 3 mots-clés **thématiques génériques**, jamais le titre recopié tel quel, jamais un nom propre/marque/acronyme isolé (voir docstring de `fetch_topic_image.py` pour les exemples bon/mauvais). Anglais en premier réflexe (catalogue plus riche), français courant en repli (noms communs seulement). Requête combinant les 2-3 concepts clés plutôt que séparés.
1bis. **Diversité visuelle entre éditions qui partagent le même moteur de fond.** Avant de construire les mots-clés, vérifier si le sujet du jour a été repéré à l'étape 0bis (règle 2, même registre) comme partageant son mécanisme causal central avec une édition récente déjà illustrée — même si les deux sujets étaient assez distincts pour être publiés tous les deux. Si oui, ne pas reconduire le même concept visuel générique que cette édition récente (ex. deux jeudis de suite illustrés par un pétrolier parce que le même choc pétrolier est en toile de fond des deux, alors que l'une porte sur l'inflation et l'autre sur les taux des banques centrales) : choisir un angle visuel ancré sur l'objet spécifique de l'édition du jour plutôt que sur sa cause commune (ex. pour un sujet sur les taux des banques centrales : façade de banque centrale, salle des marchés, graphique de taux — pas « pétrolier », déjà utilisé la semaine précédente pour le sujet inflation).
2. `PEXELS_API_KEY` déjà en variable d'environnement :
```bash
python3 scripts/social/fetch_topic_image.py "{mots-clés}" --count 5 --out /tmp/topic-image-candidates
```
3. Regarder chaque candidat (Read tool), choisir le plus pertinent — jamais un choix mécanique sur le premier résultat. Écarter tout candidat avec un visage reconnaissable ou pouvant laisser croire qu'il représente une personne réelle liée au sujet, tout candidat hors-sujet ou de mauvaise qualité, et tout candidat de type photomontage stock clicheté (icônes de cadenas flottantes, texte incrusté dans l'image, mains désincarnées touchant un hologramme). **Pour un sujet franco-français, vérifier le drapeau/la langue visible sur chaque candidat, pas seulement la pertinence thématique de surface**, réflexe utile quelle que soit la source.
4. **Si aucun candidat Pexels ne convient (ou si le script échoue) : ne pas publier sans image.** Retomber directement sur la photo par défaut du registre — même procédure que le point 9 de l'Inspecteur (`docs/routine-inspection-prompt.md`, section « Corrigé seul »), à appliquer ici en amont plutôt que d'attendre le passage de l'Inspecteur une heure plus tard (l'Inspecteur reste un filet de sécurité redondant, pas le mécanisme principal) : recadrer `assets/social/pub-photos/{registre}.jpg` en carré 1080×1080 et large 1600×900 vers `assets/social/topic-images/{AAAA-MM-JJ}.jpg`/`-wide.jpg`, écrire `{AAAA-MM-JJ}.json` (photographe/lien déjà connus dans `assets/social/pub-photos/credits.json`, note explicite « banque de secours par registre, pas une photo dédiée au sujet du jour »), puis insérer le bloc `<figure class="article-image">` et les meta `og:image`/`twitter:image`/JSON-LD comme à l'étape 5 si un candidat avait été retenu.
5. Si un candidat Pexels convient :
```bash
python3 scripts/social/use_topic_image.py {candidat choisi} --date {AAAA-MM-JJ} --credits /tmp/topic-image-candidates/credits.json
```

**Générer et attacher l'image Instagram, via `<enclosure>`.** `pip install --quiet playwright` (idempotent), puis image carrée 1080×1080 :
- **Photo retenue** : template photo (fond photo, dégradés noirs haut/bas, titre + encart noir des 3 scénarios) :
```bash
python3 scripts/social/generate_instagram_image.py --data /tmp/ig-data.json --output assets/social/instagram/{AAAA-MM-JJ}.png --template scripts/social/instagram-photo-template.html --photo assets/social/topic-images/{AAAA-MM-JJ}.jpg
```
- **Aucune photo retenue** (défaut) :
```bash
python3 scripts/social/generate_instagram_image.py --data /tmp/ig-data.json --output assets/social/instagram/{AAAA-MM-JJ}.png --template scripts/social/instagram-template.html
```
`/tmp/ig-data.json` (les deux cas) :
```json
{
  "title": "{h1 du jour}",
  "context": "{paragraphe de contexte, voir ci-dessous}",
  "scenarios": [
    {"kind": "favorable", "label": "{reformulation courte et simple du scénario favorable}"},
    {"kind": "stable", "label": "{reformulation courte et simple du scénario stable}"},
    {"kind": "degrade", "label": "{reformulation courte et simple du scénario dégradé}"}
  ]
}
```
Volontairement **aucun pourcentage** sur l'image (effet teaser). Le mot du scénario (Favorable/Stable/Dégradé) s'affiche déjà en toutes lettres à côté de la flèche colorée (généré automatiquement par le script à partir de `kind`, rien à écrire pour ça).

**Wording de `context` et des 3 `label` : à rédiger spécifiquement pour l'image, jamais un copier-coller du site.** Les scénarios repris tels quels depuis les titres de cartes du site (`scenario-mini-title`, étape 6) se lisent comme un code une fois isolés sur l'image — ces titres sont écrits pour vivre juste au-dessus du paragraphe `why` et de la jauge chiffrée, pas seuls sur un teaser. Sur l'image, personne n'a ce contexte : écrire donc une **reformulation courte et simple** de chaque scénario (même idée, mots simples, sans métaphore ni image littéraire qui suppose de connaître déjà le sujet — ex. préférer « Un accord de paix est signé » à « Une trêve qui tient enfin », préférer « Les combats continuent au même rythme » à « Le front s'enterre pour l'hiver »), compréhensible par quelqu'un qui découvre le sujet en scrollant, sans avoir lu l'article ni la légende.

**`context` : UNE SEULE question simple et factuelle affichée sous le titre, jamais une phrase de mise en scène.** Une phrase du type « les pourparlers américains butent sur le Donbas : cessez-le-feu proche, guerre gelée, ou embrasement avant l'hiver ? » fait trop d'image (journalistique, scène plantée) et surtout **reformule déjà les 3 scénarios dans la phrase elle-même**, alors qu'ils sont juste en dessous dans l'encart — redondant. Ce qu'il faut : la question brute que les 3 scénarios répondent, rien de plus, posée simplement. **Recycler `h2.section-title`** (déjà écrit à l'étape 3 comme « reformulation courte et pédagogique de la question », donc déjà calibré pour ça) **plutôt que la meta `description`/`og:description`** (trop narrative, elle raconte le contexte au lieu de poser la question) **ou la question posée brute** (trop longue). Recopier `h2.section-title` verbatim — un seul paragraphe, une seule couleur (jamais deux champs séparés type accroche/contexte sur deux lignes). Structure finale de l'image : titre → **question simple** → les 3 réponses possibles (scénarios). Exemple (édition Ukraine, `h2.section-title` recyclé tel quel) : « La guerre en Ukraine va-t-elle enfin s'arrêter ? » Committer le PNG (et la photo + fiche de provenance le cas échéant). Ajouter dans l'`<item>`, juste après `</category>` et avant `<description>` :
```xml
<enclosure url="https://lesscenarios.fr/assets/social/instagram/{AAAA-MM-JJ}.png" length="{taille en octets}" type="image/png"/>
```
`{taille en octets}` = taille réelle du fichier (le script l'affiche, ou `stat -c%s`), jamais une valeur inventée. Si le flux dépasse ~30 items, retirer les plus anciens **du flux XML uniquement** (jamais les fichiers `archives/` ni les images déjà générées).

**Si une photo a été retenue, mettre à jour `og:image`/`og:image:width`/`og:image:height`/`og:image:alt`/`twitter:image` et le `image` du JSON-LD — sur `index.html` ET `archives/{AAAA-MM-JJ}.html`** : remplacer par `https://lesscenarios.fr/assets/social/instagram/{AAAA-MM-JJ}.png`, largeur/hauteur `1080`/`1080`, `og:image:alt` = courte description factuelle de la photo. **Si aucune photo retenue, ne rien changer** (reste sur l'image générique).

**Image en tête d'article — cover plein écran avec titre en incrustation.** Traitement « couverture de magazine » : photo plein bleed (100vw edge-to-edge), eyebrow/h1/date en incrustation ancrés en bas de l'image sur un dégradé sombre, légende de la photo en footnote tout en bas de page (voir plus bas). **Deux structures possibles selon qu'une image a été retenue ou non — ne jamais mélanger les deux :**

**Cas 1 — une image a été retenue** (`use_topic_image.py` a produit `assets/social/topic-images/{AAAA-MM-JJ}-wide.jpg`) : `eyebrow`/`h1`/`pubdate` migrent à l'intérieur de la figure, dans `.article-image-overlay` — ils ne sont donc plus des enfants directs du premier `<div class="wrap">` de `.hero`. Structure complète de l'ouverture de `<section class="hero" id="contexte">` :
```html
<section class="hero" id="contexte">
  <figure class="article-image">
    <div class="article-image-photo-wrap">
      <img class="article-image-photo" src="assets/social/topic-images/{AAAA-MM-JJ}-wide.jpg" alt="{description factuelle courte de la photo}">
      <div class="article-image-scrim"></div>
      <div class="article-image-masthead">
        <img class="article-image-logo" src="assets/logo.svg" alt="">
        <span class="article-image-wordmark">Scéna<span>rio</span></span>
      </div>
      <div class="article-image-overlay wrap">
        <p class="eyebrow">{Jour}, {registre}</p>
        <h1>{titre du jour}</h1>
        <p class="pubdate">Publié le {date}</p>
      </div>
    </div>
  </figure>
  <div class="wrap">
    <p class="share-inline">
    ...(reste de section.hero inchangé : share-inline, toc, question-box, dek, etc.)
```
`{description factuelle courte}` : la même que celle déjà rédigée pour `og:image:alt`, pas une nouvelle rédaction. **Le titre EST maintenant dans l'image** (contrairement à l'ancienne règle « pas de titre dans l'image », abandonnée le 29 août) : c'est le seul `<h1>` de la page, pas une redondance — rien d'autre à afficher au-dessus.

**Cas 2 — aucune image retenue** (pas de fichier `-wide.jpg`) : pas de `<figure>` du tout, `eyebrow`/`h1`/`pubdate` reviennent en texte simple, enfants directs du premier `<div class="wrap">`, comme avant le 29 août :
```html
<section class="hero" id="contexte">
  <div class="wrap">
    <p class="eyebrow">{Jour}, {registre}</p>
    <h1>{titre du jour}</h1>
    <p class="pubdate">Publié le {date}</p>
    <p class="share-inline">
    ...
```
Jamais bloquant pour la publication — reporter le même choix (cas 1 ou cas 2) sur `archives/{AAAA-MM-JJ}.html`.

**Crédit photo en footnote, dans `<footer>`, jamais dans le corps de l'article** (une légende juste sous le cover plein écran arriverait trop tôt, avant même le premier mot de l'article). Seulement si une image a été retenue (cas 1), ajouter/mettre à jour **à l'intérieur de `.footer-bottom`, comme premier enfant, avant `.legal-links`** — jamais juste au-dessus de `.footer-bottom` avec son propre filet de séparation, ça donne l'impression de deux footnotes empilées au lieu d'une seule :
```html
<footer>
  <div class="wrap">
    <div class="footer-bottom">
      <p class="footer-photo-credit"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8.5a1.5 1.5 0 0 1 1.5-1.5h2l1-1.5h7l1 1.5h2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z"/><circle cx="12" cy="12.5" r="3.2"/></svg> Photo d'illustration. {photographe} / <a href="{pexels_url}" target="_blank" rel="noopener noreferrer">Pexels ↗</a></p>
      <div class="legal-links">...</div>
    </div>
  </div>
</footer>
```
**Icône appareil photo (`<svg>`) toujours identique, en tête, quel que soit le sujet du jour** (purement décorative — jamais une icône différente par photo/registre, jamais retirée). `{photographe}`/`{pexels_url}` viennent de la fiche de provenance (`assets/social/topic-images/{AAAA-MM-JJ}.json`). **« Photo d'illustration. » en tête du texte, toujours, mot pour mot, jamais retiré ni reformulé** : la recherche Pexels se fait par mots-clés thématiques génériques, jamais le lieu/la scène exacte du sujet du jour — la photo retenue n'est donc presque jamais littéralement l'événement/le lieu dont parle l'article (ex. une photo du détroit du Bosphore utilisée pour un article sur le détroit d'Ormuz, deux détroits différents). Cette mention lève toute ambiguïté pour un lecteur qui suppose que la photo illustre littéralement le fait relaté. Si aucune image (cas 2), ne pas insérer ce `<p>` — `.footer-bottom` garde seulement `.legal-links`. Styles `.article-image*`/`.footer-photo-credit` déjà dans le gabarit.

9. **Ne rien faire de plus pour Telegram.** Le teaser (`sendMessage`) et le sondage natif (`sendPoll`, options venant du `<category>`) sur `@scenario_fr` sont gérés automatiquement par Make.com à partir de `feed.xml` (voir `docs/ARCHITECTURE.md`) — jamais d'appel direct à l'API Telegram depuis cette session (`api.telegram.org` bloqué par la politique réseau de l'environnement).
10. Ne jamais modifier `contact.html`, `le-projet.html`, `newsletter.html`, `mentions-legales.html`, `politique-de-confidentialite.html`, `robots.txt`, ni aucun fichier déjà présent dans `archives/` daté d'un jour antérieur.
11. `git add`, `git commit` (message clair avec date et sujet), `git push origin main` directement — **jamais sur une autre branche**.
~~11bis. Envoyer la notification push (OneSignal) depuis cette routine.~~
**L'envoi push est géré par Make.com, jamais par cette routine.** Le
scénario Make qui poste déjà sur Telegram/Twitter/Instagram/Facebook/
LinkedIn/Bluesky à partir de `feed.xml` inclut un module OneSignal
(`contents`/`url` tirés directement de l'item RSS). **Ne jamais
réintroduire l'appel OneSignal direct depuis cette session** — double
envoi garanti (une notif de la routine + une de Make). Le suivi des
envois se fait côté Make/dashboard OneSignal, pas dans ce dépôt.
12. Résumé intermédiaire (sujet retenu, probabilités des 3 scénarios, ce qui a été publié, **et la décision graphique — voir juste en dessous**). **Ce résumé n'est pas la fin de l'exécution** — ne jamais le présenter comme un point d'arrêt ni comme « terminer par » : l'étape 13 ci-dessous fait partie de la même exécution quotidienne et suit obligatoirement, dans la même session.

13. **Traduction anglaise de l'édition du jour — obligatoire, jamais une routine annexe optionnelle ou hors périmètre, jamais un simple « nice to have ».** Une fois l'édition française publiée sur `main`
    (étape 11 ci-dessus terminée, push confirmé) : ce qui est obligatoire, c'est de vérifier que le workflow automatique a réussi et de rapporter clairement son statut (réussi ou échoué) — **pas** de garantir par tout moyen (y compris une traduction manuelle) que l'anglais soit publié le jour même (voir garde-fou ci-dessous, changé le 12 septembre 2026).

    **La traduction elle-même est automatisée depuis le 11 septembre 2026**
    (`scripts/en/translate_daily.py` + `.github/workflows/translate-en.yml`,
    appel direct à l'API OpenRouter, hors périmètre agent — voir
    `docs/ARCHITECTURE.md` § « Automatisation éditoriale »). Ce workflow se
    déclenche tout seul sur le push de l'étape 11 et produit `en/index.html`
    + `en/archives/{AAAA-MM-JJ}.html` en général en moins d'une minute.
    **Ne pas retraduire le contenu à la main** : attendre une minute, puis
    `git pull origin main` pour récupérer son commit `[en] traduction
    automatique de l'édition du jour`.

    **Depuis le 12 septembre 2026, le script couvre aussi l'image sociale
    EN** (`en/assets/social/instagram/{AAAA-MM-JJ}.png`, générée via
    Playwright directement par le workflow — voir
    `generate_en_social_image()` dans `scripts/en/translate_daily.py`) en
    plus du badge EN sur `archives.html`, de l'item `en/feed.xml` et de la
    mise à jour de `sitemap.xml`/`sitemap-news.xml` : **rien à faire à la
    main dans le cas courant**. Repli automatique et documenté sur
    l'image générique du site si la génération échoue (Chromium
    indisponible sur le runner...) — dans ce cas seulement, se référer à
    `docs/routine-en-prompt.md` étape 7 pour la régénérer à la main.

    **Si `en/archives/{AAAA-MM-JJ}.html` n'existe toujours pas après le
    pull** (workflow en échec, secret `OPENROUTER_API_KEY` absent ou
    expiré, panne OpenRouter...) : **ne plus traduire soi-même** [changé
    le 12 septembre 2026 — l'ancien garde-fou manuel coûtait un budget
    d'agent disproportionné (~20-30 min par édition : recherche de
    contexte, relecture, publication complète) pour compenser un
    incident que le workflow doit résoudre lui-même]. Se contenter de :
    constater l'échec (`en/archives/{AAAA-MM-JJ}.html` absent après le
    pull), consulter si possible le run GitHub Actions concerné
    (onglet Actions du dépôt, workflow « Traduction EN — filet de
    sécurité ») pour en noter la cause visible, puis le signaler
    clairement dans le résumé final (étape 12) comme un volet EN non
    publié aujourd'hui — jamais comme un non-événement silencieux, et
    jamais interprété comme « il n'y avait rien à traduire aujourd'hui ».
    `docs/routine-en-prompt.md` reste la procédure de référence
    documentée pour qui corrige le script/workflow, mais n'est plus une
    action à exécuter automatiquement par cette routine quotidienne.

    **Incident du 11 septembre 2026 (corrigé) : une exécution a publié l'édition française puis délégué la suite à un sous-agent borné explicitement à « l'étape 12 », ce qui a fait sauter l'étape 13 en la faisant passer pour une routine séparée hors périmètre.** Si cette exécution délègue tout ou partie du travail à un sous-agent, **le périmètre donné au sous-agent doit toujours couvrir explicitement l'étape 13, jamais s'arrêter à l'étape 12** — le mandater seulement jusqu'au résumé de l'étape 12 laisse la traduction anglaise non faite malgré son caractère obligatoire ci-dessus. Le résumé final rapporté à l'utilisateur (ou dans la notification de fin de tâche) doit toujours couvrir les deux volets, FR et EN.

**Traçabilité de la décision graphique, toujours, même quand la réponse est non.** Le résumé de l'étape 12 doit toujours contenir une ligne explicite sur `.dc-chart-box` : soit « Graphique : [KPI retenu], [N] points, [source] », soit « Graphique : aucun — [KPI 1] et [KPI 2] ne passent pas [le(s) critère(s) manquant(s)] ». Même chose dans le message de commit. But : éviter d'avoir à reconstituer après coup, en cherchant dans le diff ou en recherchant soi-même si les données existaient, si l'évaluation a réellement eu lieu ce jour-là ou si le sujet a simplement été passé sous silence — l'absence de graphique doit toujours être une décision visible, jamais une simple absence de trace.

Utilise WebSearch pour la recherche du sujet et la vérification factuelle (au moins deux sources distinctes recoupées). Respecte strictement les restrictions de l'étape 1.
