# Modèles OpenRouter dans les workflows GitHub

Référence technique : quel modèle OpenRouter tourne sur quel workflow, à
quelle fréquence, pourquoi, et les incidents réels déjà rencontrés par
modèle. Voir `docs/BACKLOG.md` ticket **B152** pour l'historique de la
répartition actuelle (décidée le 18 septembre 2026).

## Vue d'ensemble

Onze workflows tournent dans `.github/workflows/`. Neuf appellent
OpenRouter pour générer du texte ; deux (`audience.yml`, `reads.yml`) ne
font que lire des données (GoatCounter, coût OpenRouter) sans appeler de
modèle.

La **recherche quotidienne** (choix du sujet, anti-doublon, faits
sourcés) devait tourner sur un trigger Claude Code Remote
(`trig_013z1speQQCqE9gvGkiwTZa7`, 6h Paris) — **ce trigger est
aujourd'hui désactivé**. En pratique, c'est donc le repli GitHub/
OpenRouter qui fait la recherche : `post-edition.yml` appelle
`scripts/edition/generate_fallback_brief.py` dès que le brief du jour
est absent, ce qui est le cas en continu tant que le trigger reste
éteint. La recherche tourne donc bien sur OpenRouter/GitHub Actions
aujourd'hui, pas hors périmètre.

**État réel, vérifié dans le code le 10 novembre 2026 : aucune tâche automatique n'utilise Claude Sonnet par défaut**
(décision du propriétaire : jamais Claude Sonnet ; modèle par défaut DeepSeek ou Gemini, voir `CLAUDE.md`).
Les modèles sont des constantes en tête de chaque script ; l'historique des décisions plus bas date d'avant ce constat.

## Articles « Décryptage » (`scripts/edition/decryptage.py`, 24 décembre 2026)

Appelé par `hot-topics.yml` : un article par jour au plus, au premier passage après 11 h, deux sujets essayés au plus. Interrupteur :
`"actif"` dans `data/decryptage.json` (ce fichier garde aussi le bilan et le coût du dernier essai).

| Tâche | Modèle | Pourquoi |
|---|---|---|
| Choix du sujet, relevé des faits, première relecture | `deepseek/deepseek-v4-flash` | peu cher ; relit le texte de Gemini, donc un regard différent |
| Rédaction (premier jet et une correction) | Claude, sur le forfait du propriétaire (`redaction_claude.py`) | sa décision du 29 décembre 2026 ; après l'édition de demain, et s'il reste assez du forfait |
| Confirmation et vérification des faits, seconde relecture, rédaction de secours | `google/gemini-3.7-flash` | rédaction choisie par le propriétaire le 24 décembre 2026, après comparaison |

Budget du propriétaire : **moins de 50 centimes par jour, toutes tâches confondues** (29 décembre 2026 ; 1 € auparavant). `DEPENSE_MAX = 0.15` : le décryptage
a sa propre limite, 0,15 $ par jour ; les dépenses des autres tâches ne le bloquent plus (30 décembre 2026). Coût mesuré d'un article : environ 0,12 $ avant réduction des textes lus à
8 000 signes ; un seul article par jour. Tâches automatiques hors décryptage, le 23 décembre 2026 : environ 0,47 $.

## Les workflows et leur modèle par défaut

| Workflow | Fréquence | Script | Modèle par défaut | Changeable au run ? |
| --- | --- | --- | --- | --- |
| `daily-preview.yml` — rédaction de l'aperçu | quotidien, vers 12 h 15 UTC | `generate_daily_edition.py` | Claude Sonnet, sur le forfait du propriétaire (`redaction_claude.MODELE_REDACTION`, ses décisions des 28 et 29 décembre 2026 ; Opus vérifie, `relecture-edition.yml`) ; secours `google/gemini-3.7-flash` par OpenRouter | Non |
| `post-edition.yml` — rédaction | quotidien, 4h30 et 5h30 UTC | `generate_daily_edition.py` | `google/gemini-3.7-flash` | Oui — input `model` ou variable de dépôt `OPENROUTER_MODEL` (à garder hors Claude) |
| `hot-topics.yml` — cartes du scénario sur les réseaux | une fois par jour | `cartes_scenario.py` | `google/gemini-3.7-flash` (écriture), `deepseek/deepseek-v4-flash` (vérification) ; environ 0,3 centime par jour | Non |
| `post-edition.yml` — question courte de l'accueil | une fois par jour | `question_accueil.py` | `google/gemini-3.7-flash` (écriture), `deepseek/deepseek-v4-flash` (vérification) ; environ 0,3 à 1,5 centime par jour | Non |
| `post-edition.yml` — cadrage de la photo d'article | une fois par jour | `use_topic_image.py` | `google/gemini-3.7-flash` (où est le sujet) ; environ 0,2 centime par jour | Non |
| `post-edition.yml` — repli recherche | tant que le trigger CCR reste désactivé | `generate_fallback_brief.py` | `upstage/solar-pro4` | Oui — même input `model`/`OPENROUTER_MODEL` |
| `edition.yml` | manuel (prototype, sans publication) | `generate_daily_edition.py` | `google/gemini-3.7-flash` | Non |
| `detection.yml` | lun/jeu/ven/sam, 1h UTC | `generate_suivi_update.py` | `openai/gpt-5.6-terra` (choix du propriétaire, 21 septembre 2026) | Non |
| `signaux.yml` | quotidien (cron-job.org) | `scripts/a_venir/verifier_resultats.py` | recherche : `deepseek/deepseek-v4-flash` ; confirmation indépendante : `google/gemini-3.7-flash` | Non — constantes `MODELE` et `MODELE_CONFIRMATION` |
| `hot-topics.yml` | mar/ven, 19h UTC | `generate_hot_topics.py` | DeepSeek et Gemini (constante `HOT_TOPICS_MODEL`) | Non — `--model` en local |
| `hot-topics.yml` — page publique « L'actualité » | quotidien ; depuis le 20 décembre 2026, relecture aux seuls passages de 5 h et 13 h (heure de Paris), les passages de 7 h et 18 h ne font pas d'appel Gemini (économie d'environ 0,20 $ par jour ; `ACTUALITE_RELECTURE=1` ou `0` force le choix) | `actualite.py` | rédaction : `deepseek/deepseek-v4-flash` ; relecture indépendante : `google/gemini-3.7-flash` | Depuis le 22 décembre 2026, la relecture est faite par `deepseek/deepseek-v4-flash` (voir plus bas). Non — constantes `MODELE` et `MODELE_VERIF` |
| `hot-topics.yml` — questions du quiz (`quiz.html`) | à chaque passage, seulement pour les actualités importantes ou majeures pas encore traitées (formule A du 22 décembre 2026 : trois questions par actualité, une par niveau) ; coût visé 1,5 à 3 centimes par jour | `quiz_ia.py` | rédaction : `deepseek/deepseek-v4-flash` ; vérification indépendante de chaque question avec sa source, par lots de 15 : `google/gemini-3.7-flash` | Depuis le 22 décembre 2026, la relecture est faite par `deepseek/deepseek-v4-flash` (voir plus bas). Non — constantes `MODELE` et `MODELE_VERIF` d'`actualite.py` |
| `hot-topics.yml` — cadrage des photos de « L'actualité » | quotidien (passage de la veille), une seule fois par photo | `point_focal.py` | depuis le 20 décembre 2026, calcul local sans modèle par défaut (décision du propriétaire : le modèle coûtait 0,15 à 0,25 $ par jour) ; `google/gemini-3.7-flash` seulement avec `POINT_FOCAL_MODELE=1` (modèle de vision, ce que DeepSeek ne fait pas) | Oui — variable d'environnement `OPENROUTER_MODEL_FOCAL` |
| `hot-topics.yml` — thèmes du moment de « L'actualité » | quotidien (passage de la veille), une fois par sujet | `themes.py` (appelé par `actualite.py`) | `deepseek/deepseek-v4-flash` (constante `MODELE`, même modèle que les résumés ; classe chaque sujet dans une liste fixe de 14 thèmes ; repli par mots-clés sans modèle) | Non — constante `MODELE` |
| `hot-topics.yml` — relecture des titres de « L'actualité » | à chaque passage, une seule fois par titre (25 décembre 2026) | `actualite.py` (`relire_titres`) | **écriture : Claude Sonnet, sur le forfait** (`redaction_claude.pour_titres`, décision du propriétaire le 29 décembre 2026) ; secours `google/gemini-3.7-flash` (constante `MODELE_TITRES`, choix du 27 décembre 2026) ; contrôle : `deepseek/deepseek-v4-flash` (`MODELE_VERIF`). Raison : 59 nouvelles jugées à l'aveugle, sources en main, par la session de travail : Gemini préféré 37 fois, DeepSeek 16, égalité 6 ; redites 6 contre 13 ; imprécisions 10 contre 9. Un premier arbitrage par un petit modèle disait l'inverse, mais il ne se confirmait pas lui-même d'une lecture à l'autre. Coût mesuré le même jour : 0,045 à 0,05 $ par passage, soit une vingtaine de centimes par jour ; Gemini est donc réservé aux nouvelles de note 3 et plus (`NOTE_TITRES`, décision du propriétaire), les autres sont écrites par DeepSeek : mesuré le 28 décembre : environ 0,04 $ par passage, dont plus de la moitié en réécritures ; le contrôle comptait « le titre est correct » comme un refus (corrigé), compensé en partie par la recherche de doublons, qui n'envoie plus que les fiches nouvelles ou retitrées ayant des mots en commun avec une autre (`a_recomparer`, trois quarts des jetons en moins). Depuis le 27 décembre 2026, la relecture couvre aussi le sous-titre, six fiches par appel, avec un contrôle précis du couple titre et sous-titre et quatre essais au plus : environ 0,012 $ pour 59 titres. C'était le coût avec DeepSeek seul ; Gemini seul : 0,125 $. Un titre rapporte un fait précis, en une vraie phrase ; une fiche qui ne raconte aucun fait (`sans_fait`) quitte le site et les réseaux | Non — constante |
| `hot-topics.yml` — nouvelles réunies de « L'actualité » | à chaque passage, seulement quand une nouvelle s'ajoute à une fiche d'aujourd'hui ou d'hier (30 décembre 2026) | `nouvelles_reunies.py` | **écriture : Claude Sonnet, sur le forfait** (`redaction_claude.pour_titres`, choix du propriétaire, 30 décembre 2026), cinq fiches par demande ; contrôle de chaque phrase : `deepseek/deepseek-v4-flash`, 0,001 $ pour dix fiches. Secours (forfait à préserver, panne) : `google/gemini-3.7-flash` écrit (`MODELE_SECOURS`, choix du propriétaire, 30 décembre 2026), DeepSeek contrôle. Raison : DeepSeek écrivait des faits d'une autre affaire et des fonctions inventées ; aucun cas chez Sonnet sur dix fiches relues. Essai sans rien publier : workflow « Essai de rédaction par Claude », champ `nouvelles` | Non — constantes |
| `hot-topics.yml` — « La pépite » (2 janvier 2027) | passages de midi et du soir, au plus une chacun | `pepite.py` | **écriture : Claude Sonnet, sur le forfait** (secours `google/gemini-3.7-flash`) ; relecture : `deepseek/deepseek-v4-flash`. Le programme vérifie en plus la phrase de preuve et les chiffres | Non — constantes |
| `hot-topics.yml` — faits anciens de « L'actualité » | à chaque passage, une seule fois par nouvelle dont le sujet est déjà paru chez nous trois jours avant ou plus (26 décembre 2026) | `actualite.py` (`ecarter_anciens`) | `deepseek/deepseek-v4-flash` repère, `google/gemini-3.7-flash` confirme ; sans confirmation, rien n'est écarté. Environ 0,002 $ par jour. Essai sur quatre jours, trois fois : 61 nouvelles comparées, seule l'analyse sur l'AfD écartée (DeepSeek seul en écartait trois de trop) | Non — constantes |
| `hot-topics.yml` — « Monde & Culture » | à chaque passage, une seule fois par nouvelle (31 décembre 2026, environ 0,1 centime par jour) | `culture.py` (`choisir`) | `deepseek/deepseek-v4-flash` : dit si la nouvelle fait découvrir une culture, et son pays ; n'écrit aucun texte | Non |
| `hot-topics.yml` — zone et domaine de chaque nouvelle | à chaque passage, une seule fois par nouvelle (25 décembre 2026) ; remplace les deux anciennes étapes « rubriques » | `actualite.py` (`classer_nouvelles`) | `deepseek/deepseek-v4-flash` (constante `MODELE`) ; environ 0,02 $ pour une semaine entière (850 nouvelles), moins de 0,005 $ par jour ensuite. Zone : France ou Monde. Domaine : Politique, Économie, Société, Sciences, Tech, Culture ou Sport | Non — constante |
| `hot-topics.yml` — seconde lecture des étiquettes douteuses | à chaque passage, seulement si une étiquette contredit les mots du texte (28 décembre 2026) | `actualite.py` (`relire_etiquettes`) | `deepseek/deepseek-v4-flash` (constante `MODELE_VERIF`) ; 51 nouvelles relues pour 0,0005 $ | Non — constante |
| `hot-topics.yml` — relecture de cohérence de « L'actualité » | quotidien (passage de la veille), une fois par fiche modifiée, sur les 3 derniers jours | `actualite.py` (`relire_coherence`) | relecture : `google/gemini-3.7-flash` (constante `MODELE_VERIF`, autre modèle que celui qui rédige) ; résumé refait : `deepseek/deepseek-v4-flash` (`MODELE`). Vérifie que titre, résumé et articles parlent du même événement ; retire l'article hors sujet, refait le résumé, ou écarte la fiche (cas AfD / budget de la Sécu, 9 décembre 2026). Recherche de doublons (même modèle) : depuis le 20 décembre 2026, seulement quand la liste des fiches a changé depuis le passage précédent | Depuis le 22 décembre 2026, la relecture est faite par `deepseek/deepseek-v4-flash` (voir plus bas). Non — constantes `MODELE` et `MODELE_VERIF` |
| `hot-topics.yml` — météo de l'actu (note sur 10) | quotidien (passage de la veille) | `climat.py` (`trancher`) | **`deepseek/deepseek-v4-flash` lit chaque actualité** : sens (« on » rassure, « off » inquiète) et force (1 neutre ou mitigée, 2 nette, 3 forte), d'où sa note : 1, 3, 5, 7 ou 9 sur 10. Bilan humain lu dans le titre (`force_du_bilan`, règle du propriétaire, 26 décembre 2026) : cinq morts ou plus, toujours « Alarmant » ; d'un à quatre, « Inquiétant », sauf guerre ou attentat. Un jour, un domaine ou un thème est la moyenne de ses nouvelles, pondérée par leur reprise dans les médias (plafond : 25), hors culture et sport pour la note du jour ; moins de cinq nouvelles : pas de note ; moins d'un point d'écart : pas de flèche. Le temps affiché est l'image de la note (0 à 2 orage, 3-4 pluie, 5 mitigé, 6-7 éclaircies, 8 à 10 soleil ; toujours un nombre entier). Un seul avis par sujet, gardé dans `data/climat-ia.json` (refait si le titre ou le résumé change), au plus 250 par passage. Constance mesurée le 25 décembre 2026 : 107 nouvelles sur 113 reçoivent la même note deux fois, aucune ne change de plus d'un cran ; 418 nouvelles relues pour 0,007 $. Repli sur les mots-clés sans clé ou en cas d'échec. Correction manuelle : `data/climat-corrections.json` (`{"id": "on"|"off"|"neutre"}`), prioritaire sur tout. Choix du propriétaire, 25 décembre 2026 : la note remplace la température (−10° à 35°), qui se lisait comme une vraie température. | Non — constante `MODELE` de `climat.py` |
| veille par flux — problématique (`--dossiers`) | manuel pour l'instant (`veille_flux.py`) | `veille_flux.py` | `deepseek/deepseek-v4-flash` | Oui — `--model` |
| `hot-topics.yml` — sujets de culture des revues spécialisées | à chaque passage de la veille | `culture.py` (`reperer`) | `deepseek/deepseek-v4-flash` : une première lecture (400 titres environ), puis une finale qui compare les meilleurs ; trois places au plus. Mesuré le 31 décembre 2026 : environ 0,008 $ par passage | Non — constante |
| `hot-topics.yml` — la une, liste commune au site, aux réseaux et au Reel | à chaque passage | `une.py` (`CONSIGNE`) | `deepseek/deepseek-v4-flash` : trois lectures additionnées. Mesuré le 1er janvier 2027 : 0,0005 à 0,002 $ par passage, soit moins de 0,01 $ par jour. Le Reel ne pose plus de question | Non — constante |
| `reel-meteo.yml` — Reel du soir | chaque soir | `generate_meteo_reel.py` (`A_L_HEURE`, `FIDELE`, `REGARD`) | textes remis à l'heure : `deepseek/deepseek-v4-flash`, vérifiés par `google/gemini-3.7-flash` ; regard sur les photos : `google/gemini-3.7-flash`. Mesuré le 1er janvier 2027 : environ 0,03 à 0,04 $ par soir. |
| `reel-meteo.yml` (« film ») — film du dimanche | une fois par semaine | `scripts/social/film.py` | verbes et légendes : Claude Sonnet, sur le forfait, `google/gemini-3.7-flash` en secours ; contrôle des légendes, choix des photos et regard final : `google/gemini-3.7-flash`. Mesuré le 31 décembre 2026 : environ 0,07 $ par film | Non — constante |
| `hebdo.yml` | dimanche, 12h UTC | `generate_weekly_recap.py` | `google/gemini-3.7-flash` | Oui — input `model` |
| `daily-preview.yml` — critique | quotidien, après le preview | `critique_preview.py` | `google/gemini-3.7-flash` | `--model` en local |
| `pub.yml` (désactivé le 13 décembre 2026) | aucun (lancement manuel seulement) | `generate_daily_pub.py` | `deepseek/deepseek-v4-flash` | Non |
| podcast | quotidien | `generate_podcast.py` | modèles gratuits en relais ; en tout dernier recours `deepseek/deepseek-v4-flash` (plus de Claude : décision du propriétaire, 10 novembre 2026) | `--modele` |
| `audience.yml`, `reads.yml` | quotidien, horaire | — | aucun modèle | — |

**Opus abandonné le 20 septembre 2026** (retour utilisateur explicite :
« opus sur openrouter dans la recherche n'apporte rien »). Voir
`docs/BACKLOG.md` ticket B152 pour l'historique des décisions antérieures.

Secret commun : `OPENROUTER_API_KEY` (les 7 workflows qui génèrent du
texte + `audience.yml` pour le KPI de coût — `bank-chiffre.yml` et
`fix-pub.yml` retirés le 19 septembre 2026 avec les scripts qu'ils
appelaient, voir `docs/ARCHITECTURE.md`).

**Point de vigilance** : dans `post-edition.yml`, la variable de dépôt
`OPENROUTER_MODEL`/l'input manuel `model` s'applique **aux deux** étapes
(rédaction et repli recherche) — les deux tournant maintenant sur Sonnet
5 par défaut, ce n'est plus un risque de bascule silencieuse d'un modèle
vers un autre comme du temps d'Opus, mais reste vrai : tester un autre
modèle de rédaction via ce canal écrase aussi temporairement celui du
repli recherche. Pas de canal séparé pour l'instant.

## Particularités réelles par modèle

**Page « L'actualité » : relecture passée de Gemini à DeepSeek** (22 décembre 2026, choix du propriétaire).
`MODELE_VERIF = MODELE` dans `actualite.py` : explications, cohérence, doublons et questions du quiz sont relus par
`deepseek/deepseek-v4-flash`, le modèle qui les rédige. Contrepartie acceptée : plus de second modèle indépendant.
Ces appels Gemini représentaient environ 0,78 $ sur 1,09 $ par jour ; estimation après changement : environ 0,40 $ par jour au total.
Essai préalable sur 20 actualités dont 4 résumés faux : les 4 ont été repérés (doublons et quiz non essayés à part).
Retour arrière : remettre `google/gemini-3.7-flash` dans `MODELE_VERIF` ; son raisonnement reste alors réduit (`effort = low`).

**`anthropic/claude-sonnet-5`** — modèle par défaut sur le JSON
structuré volumineux (rédaction, détection, traduction).
- 14 septembre 2026 : au tout premier vrai appel, Sonnet a tourné plus
  de 16 minutes sans répondre (raisonnement étendu jamais désactivé) —
  corrigé en ajoutant `"reasoning":{"enabled":false}` pour tout modèle
  `anthropic/*`.
- 16 septembre 2026 : `translate_daily.py` tournait jusque-là sur
  DeepSeek ; basculé sur Sonnet 5 après un 2e incident de troncature/
  segments manquants sur DeepSeek (« si pb de modèle on peut passer sur
  un modèle un peu plus puissant », retour utilisateur). `max_tokens`
  relevé de 8000 à 16000 à cette occasion.

**`anthropic/claude-opus-5`** — [RETIRÉ le 20 septembre 2026, gardé ici
comme repère historique, plus jamais utilisé] recherche quotidienne
uniquement du 18 au 20 septembre 2026 (voir B152). Même famille que
Sonnet côté API : le garde-fou `"reasoning":{"enabled":false}`
(`anthropic/*`) s'appliquait aussi à Opus, aucun quirk spécifique
n'avait été identifié — le retrait est un choix de rapport
qualité/coût (« n'apporte rien »), pas un incident technique.

**`openai/gpt-5`** — seul le récap hebdomadaire l'utilise, depuis un
comparatif réel fait par l'utilisateur sur la même semaine. Deux quirks
trouvés au premier test (16 septembre 2026) :
- Il impose son raisonnement interne et **refuse qu'on le désactive**
  (« Reasoning is mandatory for this endpoint and cannot be disabled »),
  contrairement à Sonnet et DeepSeek.
- Avec `max_tokens=3000` (suffisant pour DeepSeek), GPT-5 a renvoyé un
  contenu **vide** — tout le budget était parti dans son raisonnement
  obligatoire. Relevé à 16000 pour tout modèle dont le raisonnement ne
  peut pas être coupé.
- **Conséquence concrète** : `generate_daily_pub.py` envoie
  `"reasoning":{"enabled":false}` **sans condition** (seul appel restant
  après le retrait de `bank_chiffre.py`/`fix_chiffre_post.py` le
  19 septembre 2026, voir `docs/ARCHITECTURE.md`) — le basculer sur GPT-5
  tel quel ferait échouer l'appel immédiatement (erreur explicite, pas un
  échec silencieux, mais à corriger avant de tester).

**`deepseek/deepseek-v4-flash`** — le moins cher, réservé aux tâches
courtes/formatées (posts pub, chiffres) et au repérage de sujets chauds
(candidats non publiés directement, filtrés par une relecture humaine).
Accepte `"reasoning":{"enabled":false}` sans problème — ce garde-fou est
appliqué pour `deepseek/*` dans `call_openrouter()` (`generate_daily_
edition.py`) depuis le 18 septembre 2026, pour permettre à
`generate_hot_topics.py` de tourner dessus sans reproduire le bug
« contenu vide » de GPT-5. Faiblesse constatée : troncature/segments
manquants sur du texte long et structuré (cause de son remplacement par
Sonnet 5 sur la traduction et sur la détection — voir B152).

**Exception assumée le 22 septembre 2026** : `critique_preview.py`
(`daily-preview.yml`) retient quand même ce modèle malgré cette
faiblesse documentée, retour utilisateur explicite privilégiant le coût
pour une tâche qui tourne quotidiennement. Mitigation appliquée plutôt
qu'ignorée : le brief envoyé est réduit aux seuls champs utiles à la
critique (`sources`/`indicateurs_kpi`/`graphique_dc_chart`, jamais
`faits_verifies`/`chronologie_cle`/etc.), ce qui coupe le prompt
d'environ moitié. Si des critiques reviennent systématiquement tronquées
ou incohérentes en pratique, rebasculer sur `openai/gpt-5` (déjà testé
pour ce script, voir historique git) plutôt que d'insister.

## Suivi des coûts existant

`audience.yml` interroge chaque jour les endpoints `/credits` et `/key`
d'OpenRouter (`update_audience.py::fetch_openrouter_cost()`) et
alimente `assets/data/openrouter-cost.json`, affiché sur
`dashboard.html` (coût d'hier, de la semaine, du mois, cumulé).

**Limite à connaître** : ces deux endpoints ne renvoient qu'un
**montant total sur tout le compte**, jamais ventilé par modèle ni par
workflow, et aucun des deux n'expose de nombre de requêtes. Impossible
aujourd'hui de savoir, depuis le dashboard, si une variation de coût
vient de la recherche (Opus, tous les jours), de la rédaction (Sonnet,
tous les jours) ou du récap hebdo (GPT-5, une fois par semaine) — il
faut croiser à la main la date et les logs de run GitHub Actions.

## Répartition retenue (18 septembre 2026)

Décision détaillée dans `docs/BACKLOG.md` ticket **B152**. Résumé :

- **Recherche quotidienne → Opus.** C'est l'étape qui demande le plus
  de jugement éditorial (sujet, sources, anti-doublon), et elle tourne
  désormais tous les jours (trigger CCR désactivé) — le candidat le
  plus justifié pour un modèle plus poussé.
- **Sujets chauds (`hot-topics.yml`) → DeepSeek.** Simple repérage de
  candidats non publiés directement, toujours filtrés par une relecture
  humaine avant promotion — enjeu qualité faible, finance une partie du
  surcoût d'Opus.
- **Détection de sujets à suivre (`detection.yml`) → resté sur
  Sonnet 5.** Erreur évitée de justesse : ce script ne fait pas du tri,
  il réestime réellement les 3 scénarios et écrit le texte **publié**
  de la mise à jour — un downgrade DeepSeek y avait été appliqué puis
  annulé le jour même.
- **GPT-5 écarté sur `hot-topics.yml`** malgré la tentation : coûte plus
  cher que DeepSeek (raisonnement obligatoire non désactivable,
  `max_tokens` à relever) pour un enjeu qualité faible sur cette tâche —
  aurait mangé une bonne partie de l'économie qui finance Opus.

**Reste ouvert** : pas de ventilation de coût par modèle/workflow (voir
« Suivi des coûts existant » ci-dessus) — à surveiller au jugé dans les
prochains jours plutôt qu'avec des chiffres précis.

## Correction du 20 septembre 2026 : Opus abandonné sur la recherche

Retour utilisateur explicite, deux jours après la répartition ci-dessus :
« opus sur openrouter dans la recherche n'apporte rien on repasse en
sonnet ». Le pari du 18 septembre (un modèle plus poussé sur l'étape à
plus fort jugement éditorial) ne s'est pas vérifié en pratique — aucun
gain de qualité observé qui justifie le surcoût par rapport à Sonnet 5.
`FALLBACK_MODEL` dans `generate_fallback_brief.py` repassé à
`anthropic/claude-sonnet-5`. Les deux autres volets de B152 (DeepSeek sur
`hot-topics.yml`, Sonnet resté sur `detection.yml`) ne changent pas — ce
n'était pas leur pari qui a échoué, seulement celui d'Opus sur la
recherche.

**Reste ouvert** : l'utilisateur envisage un autre modèle spécifiquement
plus fort en recherche (pas nécessairement un simple retour au statu quo
d'avant le 18) — pas encore choisi, voir `docs/BACKLOG.md` ticket B152.

## Recherche de doublons : retour sur Gemini (23 décembre 2026)

DeepSeek réunissait des nouvelles sans rapport (Yémen et Irak, deux visites de musée). `MODELE_DOUBLONS = google/gemini-3.7-flash`
dans `scripts/edition/actualite.py` ; la recherche tourne à chaque passage (environ 0,012 $ l'appel).

## Photo portant le titre ou le logo d'un média (25 décembre 2026)

Gemini (`google/gemini-3.7-flash`, `point_focal.texte_incruste`, demande du propriétaire du 25 décembre 2026) regarde chaque photo de média avant sa publication sur les réseaux (actualités, carrousel, Reel) : titre, bandeau ou logo ajouté = photo écartée, celle d’un autre article du même sujet la remplace. DeepSeek ne lit pas les images. Depuis le 29 décembre 2026 (rappel du propriétaire), même regard sur chaque photo affichée sur le site, une seule fois par photo (`photos_site.py`, réponses dans `data/photos-controle.json`) : environ 0,0016 $ par photo, 20 à 40 nouvelles photos par jour, donc 0,03 à 0,07 $ ; plafond de 60 photos par passage. Depuis le 30 décembre 2026, la même question vérifie aussi que la photo va avec le titre (`point_focal.accord_photo`) : même appel, même coût, plus au maximum 15 photos anciennes par passage. Même modèle pour décider si notre photo d'archive convient sans aucun doute (`point_focal.archive_sure`) : environ 0,0023 $ par nouvelle, 6 au plus par passage.

## Photo du scénario : illustre-t-elle le sujet ? (25 décembre 2026)

Gemini (`google/gemini-3.7-flash`, même modèle que les autres contrôles de photo, `generate_daily_edition.photo_convient`) regarde les photos proposées pour l'aperçu de l'édition, cinq au plus par aperçu, et s'arrête à la première qui convient. Contrôlé sur deux photos : l'écran « Secured » d'un article sur un piratage est refusé, l'usine de l'édition du 26 décembre est acceptée.

## Photo d'un décès : une seule personne (23 décembre 2026)

Gemini (`google/gemini-3.7-flash`, `point_focal.nombre_de_personnes`) compte les personnes sur les photos des seuls décès publiés
sur les réseaux (la détection locale manque les profils). Quelques appels par décès.

### Test de sept modèles sur la recherche de doublons (23 décembre 2026)

Journées du 21 et du 23 décembre, deux essais chacune, regroupements jugés à la main. Décision du propriétaire : **garder Gemini**.

| Modèle | Doublons trouvés | Fausses fusions par essai | Prix par appel |
|---|---|---|---|
| Gemini 3.7 Flash | 85 % | 1 | 0,0135 $ |
| GLM 5.3 Flash | 76 % | 1,8 | 0,0023 $ |
| GPT-6 Luna | 66 % | 0,5 | 0,0014 $ |
| DeepSeek V4 Flash | 80 % | 5 | 0,0009 $ |
| Qwen 3.8 Flash | 78 % | 9 | 0,0020 $ |
| Solar Pro 4 | 56 % | 7 | 0,0048 $ |

Mistral 5 Flash : sans réponse dans 5 essais sur 6.

### Date de naissance sur les cartes de décès (23 décembre 2026)

`google/gemini-3.7-flash` (`MODELE_NAISSANCE`, scripts/edition/reseaux.py) : un appel par carte de décès, rare. La date n'est gardée que si elle donne exactement l'âge annoncé par les articles.

## Relecture des images publiées (24 décembre 2026)

`google/gemini-3.7-flash` (`OPENROUTER_MODEL_CONTROLE`, `scripts/social/controle_publications.py`) regarde une fois chaque image finie du jour (une vingtaine) ;
une seconde lecture seulement si un défaut est vu. C'est le second des deux contrôles indépendants, le premier n'appelle aucun modèle.
Coût à relever sur OpenRouter après une journée complète ; il compte dans le plafond quotidien.

## Portraits de la banque : aucun texte sur la photo (29 décembre 2026)

`google/gemini-3.7-flash` (`enrichir_banque.sans_texte`) : un avis par portrait nouveau, après les contrôles gratuits (licence, un seul visage). Environ 0,2 centime la photo, moins de 2 centimes un jour ordinaire. Une photo refusée n'est plus jamais regardée. Essai du 29 décembre : neuf réponses justes sur neuf.

## Thèmes qui manquent à la banque (2 janvier 2027)

`deepseek/deepseek-v4-flash` (`OPENROUTER_MODEL_MANQUES`, `enrichir_banque.proposer_themes`) : une question par jour, moins d'un dixième de centime. Puis douze regards de Gemini au plus sur les photos trouvées, environ trois centimes.

## Photos de thème de la banque (24 décembre 2026)

`google/gemini-3.7-flash` (`OPENROUTER_MODEL_THEME`, `scripts/edition/enrichir_banque.py`) : un avis par photo nouvelle, neuf au plus par thème, seulement quand un passage
est lancé à la main pour des thèmes choisis.

## Nouvelles dépassées (26 décembre 2026)

`actualite.py`, `retirer_depassees()` : une nouvelle qu'une plus récente rend fausse (« La trêve tient », puis des frappes juste après la trêve)
quitte tous les écrans. Modèle : `google/gemini-3.7-flash` (constante `MODELE_DEPASSEES`), un appel par passage au plus, sur les nouvelles de note 3
et plus des dernières 24 heures ; environ 0,0035 $ par appel. Essai sur le cas réel : Gemini juste 5 fois sur 5 ; `deepseek/deepseek-v4-flash`
a oublié la contradiction une fois sur trois et en a inventé une.

## Économies du 26 décembre 2026 (accord du propriétaire)

Dépense mesurée dans les journaux du 22 au 26 décembre : environ 0,47 $ par jour pour les tâches automatiques, hors essais et relances.

- **Doublons** : une nouvelle de note 1 n'est comparée par le modèle payant qu'à son arrivée (`sans_mineures_comparees`). Le filet gratuit la
  surveille toujours à chaque passage. Elles ne sont pas exclues tout à fait : 35 des 408 fiches déjà fusionnées étaient de note 1.
- **Décryptage** : après le relevé des faits (DeepSeek, environ 0,002 $), il faut quatre faits déjà prouvés par deux médias (`RECOUPES_MIN`) avant
  tout appel à Gemini. Essais : 2 faits pour le sujet refusé faute de sources, 7 à 21 pour six autres relevés. Un sujet bien sourcé dont le texte
  échoue au contrôle final reste payé : ce seuil ne peut pas le prévoir.

## Faits du podcast (28 décembre 2026)

Le texte parlé est comparé à l'édition, phrase par phrase, avant la voix : `google/gemini-3.7-flash`, environ un centime par épisode (`texte_narration.phrases_sans_source`).

## Contrôle de la voix du podcast : service de secours (26 décembre 2026)

Chaque partie lue est transcrite puis comparée au texte. Le service gratuit de Google reste le premier choix, mais une seule fois et 60 secondes
au plus ; ensuite `google/gemini-3.7-flash` par OpenRouter prend le relais (environ 1 centime par épisode, seulement en cas de panne du gratuit).
Le 26 décembre, les réessais sur le service gratuit avaient duré plus de 40 minutes et l'épisode n'était pas sorti.

## Où passe l'argent (28 décembre 2026)

Total OpenRouter du jour : 1,19 $. L'actualité et les réseaux, cinq passages : 0,43 $. L'édition du lendemain, préparée deux fois ce jour-là : 0,26 $.
Le reste, environ 0,50 $ : surtout les essais et corrections demandés en conversation, et quelques appels qui ne notaient pas leur coût (photos, voix, images).
Décision du propriétaire : Claude, sur son forfait, relit l'édition (`docs/relecture-edition.md`) et écrit les textes demandés en conversation ; le reste demeure sur OpenRouter.
Tous les appels sauf la voix du podcast notent désormais leur coût ; comparer leur somme à `usage_daily` (`/api/v1/key`).

Secours de la relecture (`relecture_claude.py`, `MODELE_SECOURS`) : `google/gemini-3.7-flash`, seulement si le jeton du forfait est refusé ou si le forfait est trop entamé.

Même affaire (`alimenter_depuis_flux.juge_affaire`) : `deepseek/deepseek-v4-flash`, une question courte seulement quand deux sujets des trois derniers jours se ressemblent (21 fois pour 117 sujets du 17 au 28 décembre 2026).

## Nouvelle limite : 50 centimes par jour (29 décembre 2026)

Mesure dans les journaux, tâches automatiques et relances : 0,71 $ le 27 décembre, 0,79 $ le 28 (dont 0,09 $ d'essai), 0,59 $ le 29 à 15 h 15.
Premier poste : la relecture de L'actualité par Gemini, 0,26 à 0,36 $ par jour ; DeepSeek sur les mêmes passages : 0,14 à 0,17 $.
`DEPENSE_MAX` : depuis le 30 décembre 2026, 0,15 $ par jour pour le décryptage seul ; les dépenses des autres tâches ne le bloquent plus.

Première économie décidée le même jour : les titres de note 3 et plus sont écrits par Claude sur le forfait, Gemini en secours quand la réserve du
propriétaire est atteinte (`relecture_edition.peut_relire`). Essai de Haiku sur dix nouvelles des 28 et 29 décembre : aucun fait inventé, meilleur que Gemini 5 fois,
égal 3 fois, moins bon 2 fois ; neuf titres sur dix acceptés au premier contrôle (DeepSeek). Le même jour, Sonnet sur les dix mêmes nouvelles : titres plus naturels, un écart avec les sources, six acceptés au premier contrôle ; le
propriétaire choisit Sonnet pour les titres et la rédaction de l'édition et des décryptages, Opus gardant la vérification de l'édition. Économie attendue : 0,12 à 0,20 $ les jours où le forfait le permet.

## Réseaux : fait nouveau ou répétition (29 décembre 2026)

`deepseek/deepseek-v4-flash` (`reseaux.MODELE_NOUVEAU`), une question par passage. Choix du propriétaire, après essai sur dix passages du 27 au 29 décembre :
environ 0,0006 $ par passage, moins d'un centime par jour. Remplace les comparaisons de mots, gardées en secours.

## Le jeton Claude d'abord (1er janvier 2027)

Décision du propriétaire : Claude sur le forfait, en lui laissant 5 % de la semaine par jour restant (`relecture_edition.PART_PAR_JOUR` ; avant, 30 à 60 % selon le jour,
si bien que toute la rédaction du 1er janvier était passée par OpenRouter). Les doublons et les nouvelles dépassées de L'actualité passent aussi à Sonnet, Gemini en secours.
Restent sur OpenRouter : les photos (Claude ne nomme pas une personne d'après son visage), les relectures indépendantes de ce que Claude écrit, la recherche des faits.
