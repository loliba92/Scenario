# Scénario — instructions de travail

Site lesscenarios.fr : une édition par jour, un podcast quotidien (flux `podcast.xml`, diffusé sur Spotify).

## Façon de répondre au propriétaire
- Vouvoiement, ton naturel et pédagogique, sans familiarité ni gros mots, pas de style « IA ».
- Ne jamais nommer le sujet de l'édition du 2 octobre.
- Quand je dis « je vérifierai » (plus tard, ce soir, demain), je pose réellement un rappel (`send_later`) et je donne l'heure ; sans rappel posé, je ne le dis pas. Le rappel ne se déclenche que si la session reste ouverte : le préciser.
- Typographie : jamais de « : », « ; », « ? » ou « ! » en début de ligne ; espace insécable avant ces signes dans les textes et les images.

## Titres et sous-titres (règle permanente du propriétaire, 27 décembre 2026)
S'applique à tout ce que j'écris moi-même et à tout ce que les programmes écrivent (site, images, réseaux, podcast, lettre). Texte de référence, repris par les programmes : `REGLE_TITRES` dans `scripts/edition/pedagogie.py`.
- **Titre très accrocheur** : le fait le plus fort d'abord (chiffre, conséquence pour les gens), verbe d'action, phrase courte. Accrocheur, jamais exagéré ni racoleur.
- **Le sous-titre n'est jamais une redite ni une paraphrase du titre** : il apporte un fait de plus (pourquoi, combien, ce que cela change, la suite). Une formule creuse compte comme une redite. Rien à ajouter : pas de sous-titre. Ce fait porte sur **la même histoire que le titre** (mêmes personnes, même événement) : « 33 Français à Cuba » suivi de « Trump se félicite » est une faute (30 décembre 2026).
- **Court : 70 caractères au plus** (30 décembre 2026), une seule idée, le mot qui frappe d'abord. Dans L'actualité, **un seul titre par nouvelle**, le même sur la page, les images et la vidéo (il n'y a plus de « titre court ») ; un titre trop long est refusé et redemandé (`TITRE_MAX`).
- **Extrêmement simple** : tout le monde comprend à la première lecture ; ni sigle, ni jargon, ni nom inconnu sans explication (« le virus Ebola », « République démocratique du Congo »).
- **Un chiffre relatif dit toujours sa référence** (30 décembre 2026) : « la meilleure année depuis 2019 », jamais « 30 millions de plus » seul ; et la référence la plus parlante (un record), pas l'année d'avant par réflexe. Titres, textes, cartes, et mes réponses au propriétaire.
- **Ce qui est prévu se dit au futur, avec son jour** (30 décembre 2026, tempête Eric écrite comme déjà là). Un danger annoncé sur une grande partie de la France (tempête, canicule, transports) est noté 4 par la veille.
- **Les dates sont vérifiées par le calendrier, sans modèle** (31 décembre 2026, une taxe « en vigueur depuis le 1er janvier » écrite la veille) : `scripts/edition/dates_texte.py` refuse un jour à venir écrit comme commencé, un jour passé écrit comme à venir, un jour de la semaine qui ne va pas avec sa date. Tout programme qui écrit un texte daté l'appelle ; une nouvelle en faute ne part pas sur les réseaux.
- **Une loi, un recours, un procès : dire ce que cela change et pour qui** (31 décembre 2026, « il manque le contexte » : « Un juge rejette le recours de Google, Meta et TikTok », sans dire quelle loi).
- Toute nouvelle consigne donnée à un modèle qui écrit un titre reprend `REGLE_TITRES`.

## Éditions
- Les éditions passées sont figées : on ne change que l'édition du jour et les futures.
  Les pages vivantes (accueil, Éditions, matières, projet, contact…) peuvent évoluer.
- `index.html` sert de modèle aux futures pages ; `preview.html` aussi pour les éditions.
- Ne pas refaire ni republier un épisode du podcast sans demande explicite (Spotify relit le flux).
- Je fusionne mes propres PR (branche de travail désignée par la session).

## Interface (UI) : vigilance obligatoire
Toute modification visuelle se vérifie à l'écran avant de la livrer, pas seulement dans le code :
1. Prendre une capture sur **ordinateur (≈ 1100 px)** et sur **téléphone (≈ 390 px)** (Playwright + Chromium installé).
2. Aucun mot coupé, aucun débordement horizontal, aucune tuile isolée sur une ligne.
3. Sur ordinateur, privilégier des ensembles compacts : les matières tiennent sur **une seule ligne**, la date et la matière sur la même ligne dans les cartes.
4. Cohérence : mêmes libellés, mêmes couleurs (doré pour les libellés de section), mêmes espacements d'une page à l'autre.
5. Une ancre ou un lien interne doit arriver au **début** de sa section (l'en-tête collant ne doit rien masquer).
6. Pas de doublons d'accès (ex. deux liens vers la même page dans un même bloc) ; une icône seule ne suffit pas si son sens n'est pas évident : ajouter un libellé.
7. Vérifier le résultat sur la page réelle générée (accueil, Éditions, édition du jour), puis relire le rendu avant de dire que c'est fait.

### Présentation « journal » (28 décembre 2026)
- Choix du propriétaire pour **toutes les pages vivantes, puis les prochaines éditions** ; toutes les éditions depuis le 12 août 2026 ont été converties à sa demande (présentation seulement, `scripts/edition/edition_journal.py`) ; les 19 premières (18 juillet au 11 août), bâties autrement, gardent l'ancien style. En place : toutes les pages vivantes (dont météo, quiz, dossiers, décryptages, suivis, newsletter, guide, recherche). Les nouvelles éditions passent dans cette présentation dès leur parution (`edition_journal.py --derniere` dans `post-edition.yml`) ; si une phrase manquait, la page garde l'ancien style et le journal du workflow dit laquelle. Cadre commun des générateurs : `scripts/edition/page_journal.py`. Pages fixes : `python3 scripts/seo/pages_journal.py <pages>` après toute retouche de la feuille commune. Suivis : `python3 scripts/seo/align_suivi_design.py` (`suivi/_gabarit.html` garde ses anciens repères, la page est convertie à sa création).
- Feuille commune : `assets/journal.css`, activée par `<html class="journal">` ; en-tête : `build_html.tete_journal()`. Claire ou sombre selon l'appareil : toujours vérifier les deux.
- Une seule police (Archivo), des filets, pas de cadres, d'émojis, de pictogrammes, de flèches (trois exceptions : la barre du bas sur téléphone, un dessin au trait et son libellé ; le même dessin léger devant « On rembobine » et le quiz, sur l'accueil et dans L'actualité, à sa demande, 29 décembre 2026 ; les logos de « Nous suivre », `assets/reseaux/`, à sa demande) ni de visuel de remplacement ; titres de section dans la couleur du texte, ocre pour les petits libellés.
- `index.html` garde le gabarit des éditions, inactif, dans `<template id="gabarit-editions">` : ne pas le retirer. Refaire l'accueil sans refaire d'édition : `python3 scripts/edition/refaire_accueil.py`.
- « On rembobine » garde son nom (choix du propriétaire, 28 décembre 2026), sous-titre « L’actu jour après jour » ; sur téléphone, juste sous la nouvelle principale.
- Le lecteur « On rembobine » suit la même présentation (29 décembre 2026, « comme si on lisait un journal »), clair ou sombre : `CSS_LECTEUR` et `js_lecteur()` dans `actualite.py`, dessins de la page météo, photo nette avec son crédit dessous, jamais de photo en fond ; la dernière page rappelle la nouvelle principale de chaque jour. Sur ordinateur (900 px et plus), deux nouvelles par page, trois sur la dernière page d'un jour au nombre impair ; sur téléphone, une seule (demande du propriétaire, 29 décembre 2026).
- Accueil : la question du scénario, courte, en grand titre, l'échéance dessous, puis la réponse dessinée (`question_accueil.py`, 28 décembre 2026). Sans version sûre : le titre de l'édition.
- `preview.html` (l'aperçu de demain) sort directement dans la présentation du site (`edition_journal.py --apercu`).
- Accueil : au moins une nouvelle française parmi les cinq, si une assez importante est parue dans la journée (`actualite.place_france`, 28 décembre 2026).
- Accueil : pas plus de deux cartes sur la même affaire parmi les cinq, si une autre nouvelle du jour assez importante peut prendre la place (`actualite.varier`, 29 décembre 2026). Même règle dans L'actualité pour les dix nouvelles visibles de chaque jour (`varier_fil`, 30 décembre 2026) : les autres suivent, sous « Voir les autres nouvelles ».
- Nouvelle demandée par le propriétaire : `"choisie": true` sur sa fiche (`data/actualite.json`) la garde visible dans L'actualité, juste après les cinq premières, sans gonfler sa note (30 décembre 2026).
- Nouvelles réunies sous une même fiche (30 décembre 2026) : toutes sont lues, aucune n'est supposée identique aux autres. Le résumé en place est gardé, sauf s'il est contredit, nuancé ou dépassé ; jusqu'à trois faits s'ajoutent dessous, visibles quand on déplie (`nouvelles_reunies.py`, champ `points`). Écrit par Claude Sonnet sur le forfait, Gemini (OpenRouter) en secours (son choix, 30 décembre 2026).
- Jamais de petite photo étirée, ni de grand vide entre deux colonnes ou sous un article (retours du propriétaire) : mesurer le blanc sous chaque texte, photos chargées, avant de montrer une image.
- Accueil : deux panneaux jamais mélangés, L'actualité (avec la météo, « On rembobine » et le quiz), puis Scénarios précédents ; aucune ligne étirée pour combler une hauteur (retours du 28 décembre 2026).
- Texte d'une édition (28 décembre 2026, « trop dense ») : 7 à 9 paragraphes de 60 mots au plus, 350 à 450 mots, 3 à 6 intertitres qui disent un fait ; une introduction (`enjeu_en_clair.text`) pose d'abord le contexte : qui, depuis quand, pourquoi ; pas de phrase creuse. Sous un titre qui est déjà la question, le sous-titre est un fait de plus (`enjeu_en_clair.lead`) et l'échéance est écrite à part (`edition_journal.echeance_si_redite`). Le bandeau d'ouverture (une phrase en grand à gauche, le contexte à droite) est présent chaque jour : ne jamais retirer un bloc du gabarit sans le dire au propriétaire.
- Photo d'une édition : jamais recoupée au milieu (30 décembre 2026, la tête de Teddy Riner coupée sur l'accueil). `use_topic_image.noter_cadrage` note où est le visage, l'accueil s'en sert (`build_html.photo_du_jour`, `vignette`). Après tout changement de photo, regarder aussi l'accueil, pas seulement l'édition.
- Encadré « Comprendre » sur fond doré très clair, comme les décryptages (29 décembre 2026).
- Pages privées (`dashboard.html`, `seo.html`, `file-sujets.html`, `sujets-detectes.html`) : même présentation ; `assets/prive.css` complète la feuille commune pour les trois dernières.
- `archives.html` et `glossaire.html` sont lus par la recherche et plusieurs programmes : après toute retouche de leur structure, essayer une recherche (« retraite » doit trouver des scénarios).
- Récap de la semaine (`hebdo/`, `scripts/hebdo/generate_weekly_recap.py`) : même présentation ; chaque sujet raconté une seule fois (photo, titre, un ou deux faits, le scénario le plus probable). Les récaps d'avant le 27 décembre 2026 gardent l'ancien style.
- Pied de page léger (demande du propriétaire, 29 décembre 2026) : ni « Scénario publie une édition chaque jour… » ni la devise, sur aucune page ; la devise reste dite à la fin du podcast.
- Jamais de texte ni de logo de média sur une photo, sur le site comme sur les réseaux (rappel du propriétaire, 29 décembre 2026, après un gros mot sur une vignette de BFM TV) : `photos_site.py` regarde chaque photo affichée une seule fois, puis prend notre photothèque (`assets/banque`), sinon la photo d'un autre article. Et notre photothèque passe avant la photo du journal quand elle convient sans aucun doute, au moindre doute la photo du journal reste (sa décision, 30 décembre 2026, « graduel » : nouvelles du jour, 6 essais par passage, `phototheque_dabord`). Elle est jugée telle que le lecteur la verra, dans les cadres du site : floue, sombre, petite, tête coupée ou mal cadrée, c'est la photo du journal (`banque_photos.defaut_de_qualite`, `photos_site.juger_archive`). Le même regard vérifie que la photo va avec le titre (30 décembre 2026 : Donald Trump illustrait une nouvelle du Bangladesh) ; dans un cadre large, jamais un portrait trop serré dont la tête serait coupée (`banque_photos.tient_en_large`).
- Revue de presse : seuls les articles vérifiés (`verifie`, `source_links.article_verifie`) sont publiés.
- Nos décryptages : sur l'accueil, une carte comme les autres ; dans L'actualité, fond doré très clair, grande photo, chapeau, « Lire le décryptage ». Sur les deux pages, l'actualité la plus importante vient d'abord, puis le décryptage prend sa place selon son importance (`decryptage_publication.place`).

## Le style de Scénario sur les réseaux (30 décembre 2026)
- « C'est notre stratégie d'avoir un vrai style » : toutes les images et les vidéos suivent `docs/charte-visuelle.md`, et prennent couleurs, polices et éléments dans `scripts/social/charte.py`, seul endroit où le style est écrit. Fond **blanc** (jamais crème ni sombre), grande photo bord à bord, filet noir qui se remplit d'ocre, étiquette ocre, grand titre resserré ; **pour une nouvelle, le titre est écrit dans la photo et l'explication dessous, sur blanc** (son idée, 31 décembre 2026 ; un décès et les cartes explicatives gardent le titre sur blanc) ; en bas, la date du jour à gauche et « Scénario » en grand à droite ; ni source ni crédit sur l'image (demande du propriétaire).
- Le Reel du soir s'ouvre sur la nouvelle la plus forte, dans un téléphone qui s'agrandit ; jamais sur un ciel d'orage. Quatre nouvelles de 7,5 secondes chacune, pour lire sans effort (quatre mesures, 31 décembre 2026 ; à 5,6 secondes c'était trop rapide) : la musique part de son vrai début et chaque grand « boum » tombe sur un changement d'image ; la photo zoome à chaque kick, toujours, mais en douceur : 4 %, 8 % au changement d'image, montée progressive (plus fort et d'un coup, elle scintillait ; `bande_son`, `SCRIPT`, demandes du propriétaire, 30 décembre 2026).
- Pied discret (date et « Scénario » en taille moyenne), sous-titre bien lisible : 46 px au moins sur les images, 54 dans la vidéo.

## Décryptages sur les réseaux (28 décembre 2026)
- Chaque décryptage part sur Instagram, Facebook et Threads (Buffer) en carrousel : une couverture, puis 2 ou 3 cartes explicatives (30 décembre 2026), toujours, même si l'information est déjà passée en nouvelle ; elles sont sur fond clair (photo nette en haut, texte noir), une petite flèche en bas à droite sauf sur la dernière. Les phrases sont recopiées mot pour mot de l'article (`decryptage.cartes`), jamais réécrites. Si le modèle ne répond pas, le programme les choisit lui-même (`cartes_de_secours`).
- Jamais de nom de média, d'entreprise ni d'expert inconnu sur une carte (« Enlève selon Le Figaro ») ; chaque intertitre d'un décryptage dit un fait, ni thème ni question.
- **« 30 secondes chrono »** (nom et mise en ligne voulus par le propriétaire, 31 décembre 2026) : les mêmes cartes se lisent en plein écran sur la page du décryptage (`avec_chrono`, `assets/chrono.js`, adresse `#30-secondes`), 130 mots au plus en tout. Un seul sujet : à ne pas confondre avec « On rembobine », qui parcourt la semaine.
- Le scénario du jour a aussi ses « 30 secondes chrono » (sa demande, 31 décembre 2026) : question, contexte, un fait, notre réponse, posées à la parution (`cartes_scenario.publier`, textes dans `data/cartes-scenario.json`, repris tels quels par les réseaux). Lien sur la page et sur l'accueil. Pas pour les nouvelles ni la météo.
- **« Synopsis »**, sans article, sous-titre « En vidéo » (nom choisi avec le propriétaire, 31 décembre 2026 ; d'abord « La vidéo ») : le dernier Reel du soir, entre « On rembobine » et le quiz, se lit sur le site (`assets/video.js`). `scripts/social/video_site.py`, lancé par `reel-meteo.yml`, garde une seule copie légère (environ 2 Mo) et son jour ; elle disparaît après quatre jours sans nouvelle vidéo.
- **Facebook : une seule carte, la première, et le lien en tête du texte** (31 décembre 2026) : il affiche plusieurs cartes en mosaïque et coupe leurs bords. Vaut pour tout ce qui a plusieurs cartes ; Instagram et Threads gardent le carrousel.

## Scénario du jour sur les réseaux (28 décembre 2026)
- **Première carte : la photo sur toute la carte, le titre seul dessus** (31 décembre 2026, scénarios et décryptages, `charte.couverture`). C'est l'image unique de l'édition, faite une seule fois à la parution : la lettre, le partage et les réseaux prennent la même. Très peu à lire : sur les cartes suivantes, un gros titre et une seule phrase courte.
- Quatre cartes : couverture, « Le contexte », « À savoir » (un fait), « Notre réponse » (la question, oui ou non avec son pourcentage, une phrase d'explication). Fond clair et petite flèche comme les décryptages. Les trois scénarios se lisent sur le site.
- Textes : `scripts/edition/cartes_scenario.py` (Gemini écrit, DeepSeek vérifie chaque phrase ; ce qui est refusé reprend la phrase de l'édition).

## Météo du soir sur les réseaux (30 décembre 2026)
- **Un Reel chaque soir, dimanche compris** (sa demande, 31 décembre 2026) : 19 h 30, et 20 h le dimanche, où il s'ajoute au carrousel « On rembobine » (19 h 07). Il coûte environ un centime. Instagram et Facebook reçoivent le Reel à la place du carrousel de la météo (demande du propriétaire : les Reels accrochent mieux) ; Threads garde le carrousel. Le Reel prend ses quatre nouvelles dans ce même carrousel (`nouvelles`, 30 décembre 2026), jamais un second choix à part.

## Nouvelles sur les réseaux : une seule règle (29 décembre 2026)
- « La nouvelle apprend-elle un fait nouveau par rapport à ce que nous avons déjà publié ? » DeepSeek lit les textes et répond (`reseaux.candidates`, `CONSIGNE_NOUVEAU`). Ne plus empiler d'exceptions ni de comparaisons de mots : si le choix est mauvais, corriger cette consigne. Les mots ne servent que de secours, quand le modèle ne répond pas.
- Une matinée sans aucune nouvelle sur Threads est signalée (`controle_publications.regles`).

## Contrôle du soir (28 décembre 2026)
- Chaque jour vers 18 h 40, une session Claude Code relit les nouvelles du jour, corrige les erreurs et améliore la règle en cause : `docs/controle-du-soir.md`, dossier préparé par `scripts/edition/controle_soir.py`.
- L'étiquette « France » ou « Monde » est relue deux fois par les programmes (`actualite.relire_etiquettes`) ; une nouvelle française et une nouvelle étrangère ne sont jamais réunies comme doublons.

## Relecture de l'édition et forfait du propriétaire (28 décembre 2026)
- L'édition de demain est écrite par Claude Sonnet sur le forfait, depuis GitHub (`redaction_claude.py`, 28 décembre 2026 ; Sonnet depuis le 29), puis vérifiée par Opus ; OpenRouter ne sert qu'en secours. La recherche des faits (le dossier) reste sur OpenRouter. Essai sans rien publier : workflow « Essai de rédaction par Claude ».
- Les décryptages sont écrits par Claude Sonnet de la même façon (29 décembre 2026), après l'édition de demain ; recherche et vérification des faits restent sur OpenRouter, Gemini écrit en secours. **Deux rendez-vous** (31 décembre 2026) : 11 h chaque jour, préparé au passage de 7 h (nouvelles de la veille et de la nuit) ; 17 h 30 seulement si une nouvelle majeure (note 5) sur une autre affaire le mérite, préparé dès que l'édition de demain est relue (`hot-topics.yml`, mode `decryptage`) ou à 15 h. Ils prennent la place de la nouvelle de 11 h 15 ou de 17 h 30 sur Instagram et Facebook (`envoi_buffer.HEURES_DECRYPTAGE`). Rien le matin : nouvel essai l'après-midi, jusqu'à 18 h. Pas de `schedule` GitHub pour une heure précise : il a 4 à 8 heures de retard ici. Un jour sans décryptage est signalé après 18 h avec sa raison (30 décembre 2026).
- Puis Claude vérifie : chaque jour, dès l'aperçu prêt, GitHub fait relire l'édition de demain à Claude, fait par fait (`relecture-edition.yml`, jeton du forfait, jamais de clé API ; `docs/relecture-edition.md`), s'il reste assez du forfait (`relecture_edition.peut_relire`) ; sinon, ou si le jeton est refusé, la même relecture passe par OpenRouter (Gemini).
- Textes demandés par le propriétaire en conversation (correction, réécriture, décryptage à la demande) : Claude les écrit et les vérifie lui-même. OpenRouter seulement pour essayer un programme qui en dépend, avec le moins d'essais possible.
- Les titres de L'actualité (note 3 et plus) sont écrits par Claude Sonnet sur le forfait, Gemini en secours (29 décembre 2026) ; le reste de L'actualité, les réseaux et le podcast automatiques restent sur OpenRouter.
- Budget OpenRouter : **moins de 50 centimes par jour, toutes tâches comprises** (29 décembre 2026 ; c'était 1 €), puisqu'une partie du travail passe sur le forfait. Annoncer le coût avant tout essai de plus de 10 centimes.
- Tout appel à OpenRouter note son coût dans le journal : « [openrouter] appel — modèle … · coût ≈ … $ » (`point_focal.noter_cout`).

## Podcast
- Texte lu à l'oreille : phrases courtes, une idée par phrase, pas de sigles épelés, reformulation « En clair », devise finale « Rien n'est écrit à l'avance ».
- Longueur du texte : 420 à 1000 mots, visée selon la matière de l'édition (`texte_narration.cible_mots`), jamais de remplissage. Avant la voix, chaque phrase est comparée à l'édition (Gemini) : une phrase que l'édition ne dit pas est retirée ou le texte réécrit.
- Un épisode manquant le matin : lire le journal du workflow `podcast-quotidien.yml`, corriger la cause, relancer pour la date du jour.

## Modèles (OpenRouter)
- Modèle par défaut de toute tâche automatisée nouvelle : **DeepSeek** (`deepseek/deepseek-v4-flash`) ou **Gemini** (`google/gemini-3.7-flash`). Jamais Claude (Sonnet ou autre) par défaut : seulement si le propriétaire le demande explicitement.
- Changer le modèle d'une tâche est une décision du propriétaire : proposer, ne pas décider. Chaque modèle et sa raison sont notés dans `docs/modeles-openrouter.md`.
- Jamais Claude Sonnet **sur OpenRouter** (il est autorisé sur le forfait, pour l'édition, les décryptages, les titres de L'actualité et les nouvelles réunies, décisions du propriétaire des 29 et 30 décembre 2026) : aucune tâche automatique n'en utilise par défaut (état vérifié dans le code le 10 novembre 2026, tableau dans `docs/modeles-openrouter.md`). Ne jamais en remettre, ni dans un script, ni dans un workflow, ni dans la variable de dépôt `OPENROUTER_MODEL`.
- Vérification des résultats de `a-venir.json` : recherche sur DeepSeek, confirmation sur Gemini (voir `docs/a-venir.md`).

## SEO
- Toute demande autour du référencement (titres, balises, Google, citation par les IA, trafic, indexation) : lire d'abord `.claude/seo-routage.md`. Il indique quel module (`.claude/skills/`) ou quel agent (`.claude/agents/`) appeler, dans quel ordre, et où corriger.
- Les agents SEO peuvent être lancés sans redemander pour une demande SEO (autorisation durable du propriétaire). Mesurer d'abord (SEOmatic, gratuit) ; Semrush est payant : ne pas l'utiliser sans demande.
- Search Console : `data/gsc/rapport.md` (mis à jour chaque jour, aussi en page privée `seo.html` et carte du tableau de bord) liste les problèmes avec l'agent à envoyer et sa mission. Problème critique ou important : envoyer ces agents sans redemander (`gsc-expert` d'abord pour les données et la connexion), corriger dans le périmètre, rendre compte. Procédure complète : `.claude/seo-routage.md`.
