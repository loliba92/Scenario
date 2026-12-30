# Format du brief éditorial (prototype)

**Statut : Phase 1, prototype.** Ce document décrit le schéma JSON produit
par la partie recherche de la routine (Claude Code — étapes 0 à 3bis de
`docs/routine-prompt.md`) et consommé par
`scripts/edition/generate_daily_edition.py` (GitHub Actions,
`workflow_dispatch` uniquement pour l'instant).

**Ce que le brief doit couvrir** : tout ce qui exige une vraie recherche
web en temps réel ou un jugement éditorial — sélection du sujet,
anti-doublon, faits vérifiés et leurs sources, décision sur les encarts
optionnels. **Ce que le brief ne couvre pas** : la rédaction elle-même
(phrases, style) — voir `docs/routine-redaction-prompt.md`.

**Emplacement** : `editorial-briefs/{AAAA-MM-JJ}.json`, un fichier par
jour — convention alignée sur `archives/fragments/{date}.html` et
`hebdo/{date}.html`, plutôt que le format "un objet par jour dans un seul
fichier" de `sources-log.json` (évite tout risque d'écriture concurrente
sur un fichier partagé entre deux process).

## Schéma

```json
{
  "date": "AAAA-MM-JJ",
  "registre": "slug du registre (voir docs/tags.md)",
  "sujet": {
    "titre_propose": "string",
    "h1": "string",
    "question_posee": "string, max 300 caractères",
    "eyebrow": "string, format '{Jour}, {registre}'",
    "angle": "string, 1-2 phrases",
    "tags": ["string"],
    "domain": "un des 6 slugs de docs/tags.md",
    "image_keywords": "string, 2-3 mots-clés thématiques EN, ou null",
    "complexite": "entier 1 à 5, voir § dédié plus bas",
    "origine_prioritaire": "string ou null, voir § dédié plus bas",
    "origine_id": "string ou null : l'identifiant du sujet de la file, voir § dédié plus bas",
    "point_de_depart": "objet, inscrit par le CODE (jamais par la rédaction) : le dossier du sujet de la file, voir § dédié"
  },
  "anti_doublon": {
    "veille_ok": true,
    "meme_registre_ok": true,
    "notes": "string"
  },
  "faits_verifies": [
    {
      "affirmation": "string",
      "chiffre": "string ou null",
      "date_du_chiffre": "AAAA-MM-JJ ou null",
      "sources": ["id de source, voir sources[].id"],
      "confiance": "haute|moyenne"
    }
  ],
  "acteurs": [{"nom": "string", "role": "string"}],
  "chronologie_cle": [{"date": "AAAA-MM-JJ", "evenement": "string"}],
  "scenarios_prospectifs": {
    "favorable": {"resume": "string", "probabilite_suggeree": 0},
    "stable": {"resume": "string", "probabilite_suggeree": 0},
    "degrade": {"resume": "string", "probabilite_suggeree": 0}
  },
  "pronostic": {
    "favori": "favorable|stable|degrade",
    "echeance": "string, date ou saison précise",
    "raison": "string, une phrase", "second": "string, une phrase", "contraire": "string, une phrase",
    "precedents": [{"cas": "string", "issue": "string", "source": "id de source, voir sources[].id"}],
    "indecision": "string, vide sauf si un fait précis manque pour trancher"
  },
  "indicateurs_kpi": [
    {"label": "string", "valeur": "string — un chiffre réel et vérifié (%, taux, montant, rang, volume...), jamais une simple tendance qualitative ('en baisse continue', 'en augmentation') — voir la contrainte dédiée plus bas", "tendance": "string"}
  ],
  "graphique_dc_chart": {
    "decision": "oui|non",
    "raison": "string",
    "serie": "null si decision=non, sinon voir § dédié plus bas pour le schéma exact"
  },
  "graphique_chiffres": {
    "decision": "oui|non",
    "raison": "string — si non : quels chiffres comparables manquent",
    "barres": "null si decision=non, sinon voir § « graphique_chiffres.barres » plus bas"
  },
  "encarts_decides": {
    "comprendre_box": [
      {"focus": "string", "rattache_a": "string (référence au fait/dek concerné)"}
    ],
    "list_box": null
  },
  "elements_incertains": ["string"],
  "a_ne_pas_affirmer": ["string"],
  "sources": [
    {
      "id": "string, référencé par faits_verifies[].sources",
      "title": "string",
      "source": "string (nom du média)",
      "url": "string",
      "image": "string ou null",
      "lang": "fr|en|other",
      "domain": "un des 6 slugs de docs/tags.md",
      "summary": "string",
      "read_minutes": 0
    }
  ],
  "revue_de_presse": [
    {
      "title": "string",
      "source": "string (nom du média)",
      "url": "string",
      "image": "string ou null (URL og:image du média, jamais téléchargée/hébergée chez nous)",
      "lang": "fr|en|other",
      "domain": "un des 6 slugs de docs/tags.md",
      "summary": "string, 1-2 phrases factuelles, jamais un avis",
      "read_minutes": 0
    }
  ],
  "articles_connexes": [
    {
      "date": "AAAA-MM-JJ",
      "titre": "string, titre exact de l'édition de cette date (tel qu'affiché dans le h1)",
      "lien": "string, raison du lien thématique avec le sujet du jour (1 phrase)"
    },
    {
      "date": "AAAA-MM-JJ",
      "titre": "string",
      "lien": "string"
    },
    {
      "date": "AAAA-MM-JJ",
      "titre": "string",
      "lien": "string"
    }
  ],
  "recommandations_redaction": ["string"]
}
```

## Champ `sujet.image_keywords` (utilisé par `generate_post_edition.py`, pas la rédaction)

2-3 mots-clés thématiques **génériques en anglais** pour la recherche de
photo de sujet (Pexels) — même règle que la routine complète
(`docs/routine-prompt.md`, étape « Image du sujet ») : jamais le titre
recopié tel quel, jamais un nom propre/marque/acronyme isolé (un lieu
générique + concept reste valable, ex. « government building paris »).
`null` si aucun concept visuel générique clair ne se dégage du sujet —
dans ce cas `generate_post_edition.py` retombe directement sur l'image
générique, sans appel Pexels.

**Sélection automatique du candidat, sans revue humaine** (décision
assumée le 14 septembre 2026, changement de comportement par rapport à
`fetch_topic_image.py` qui documente une sélection humaine par défaut) :
`generate_post_edition.py` retient le premier candidat renvoyé par
Pexels pour cette requête, jamais un choix éditorial. La qualité du
résultat final dépend donc entièrement de la précision des mots-clés
choisis ici — les mêmes précautions que la routine complète restent
valables (pas de visage reconnaissable suggéré, pas de photomontage
stock clicheté), même si elles ne sont plus vérifiées après coup.

## Champ `sujet.complexite` (utilisé par `generate_daily_edition.py` et la rédaction)

Ajouté le 16 septembre 2026, retour utilisateur : entier de 1 à 5,
question à se poser au moment de la recherche : **« un lecteur français
grand public, sans connaissance préalable du domaine, comprend-il ce
sujet sans effort ? »**

- **1-2** : sujet limpide (un chiffre qui monte/baisse, une décision
  simple à comprendre même sans contexte).
- **3** : nécessite au moins un mécanisme ou un acteur/dispositif à
  expliquer pour suivre le fil (ex. un mécanisme réglementaire, un
  dispositif à plusieurs seuils).
- **4-5** : plusieurs mécanismes imbriqués, ou un domaine technique
  (financier, juridique, scientifique) sans équivalent grand public
  immédiat.

**Palier 3 pour tous (24 décembre 2026) :** sous 3, `generate_daily_edition.py` relève la note à 3 pour la rédaction, et
`enjeu_en_clair` est exigé sur tous les sujets. Règle commune à tout le site : `scripts/edition/pedagogie.py`.

**Plancher pour les sujets scientifiques et techniques (16 octobre 2026) :**
quand `sujet.domain` est `sciences`, `sciences-environnement`, `technologie`,
`tech` ou `sante`, la recherche note au moins **4**, sans exception — le
jargon de ces domaines n'a pas d'équivalent grand public. Si elle note moins,
`generate_daily_edition.py` relève la note à 4 pour la rédaction (sans
toucher au nombre d'encadrés « Comprendre » décidé par la recherche), et la
rédaction doit alors produire `enjeu_en_clair` (voir
`docs/routine-redaction-prompt.md`).

**Ce champ pilote deux choses en aval, jamais à recalculer ailleurs :**
- `encarts_decides.comprendre_box` : au moins 1 élément toujours requis ;
  **exactement 2 à partir de complexite ≥ 3** (voir § Règles de validité
  plus bas, vérifié par `generate_daily_edition.py`).
- Le niveau d'exigence pédagogique de la rédaction elle-même — **trois
  paliers, pas un simple seuil binaire** (corrigé le 23 septembre 2026,
  retour utilisateur : un sujet à 5/5 combinant plusieurs mécanismes
  imbriqués — ex. transmission d'un choc pétrolier aux taux directeurs
  de deux banques centrales différentes, plus le contexte géopolitique
  qui la motive — recevait jusqu'ici le même traitement qu'un sujet à
  3/5 à un seul mécanisme). Voir `docs/routine-redaction-prompt.md` §
  Règles de style pour le détail exact de chaque palier :
  - **1-2** : pas d'effort supplémentaire.
  - **3** : phrases courtes, chaque terme technique expliqué en incise.
  - **4-5** : le palier 3, PLUS une explication directe, sans analogie, du
    mécanisme central, ET le lien de cause à effet entre les
    mécanismes imbriqués explicité pas à pas plutôt que juxtaposé.

Une note **délibérément haute sur un sujet qui n'est pas réellement
complexe** revient à forcer un 2e `comprendre_box` sans matière
distincte — le même garde-fou anti contenu artificiel que pour l'encart
lui-même s'applique ici : la note doit refléter une vraie difficulté de
compréhension, jamais être gonflée pour obtenir plus d'encarts.

## Champ `revue_de_presse` (utilisé par `generate_post_edition.py`, pas la rédaction)

Ajouté le 14 septembre 2026 pour automatiser `sources-log.json`/
`sources.html` — voir `docs/routine-prompt.md`, § « Revue de presse » pour
la règle éditoriale complète (2 à 5 liens croisés pendant la recherche,
même hors sujet du jour, jamais un avis dessus). **Distinct de `sources[]`
ci-dessus** : `sources[]` porte les sources qui servent directement aux
`faits_verifies` de l'édition du jour (presque toujours sur le même
sujet) ; `revue_de_presse` porte au contraire des articles croisés au
passage, pas forcément liés au sujet du jour, gardés juste pour leur
intérêt factuel propre — les deux listes ne se recoupent pas forcément et
aucune des deux ne doit être déduite de l'autre.

`generate_post_edition.py` construit l'entrée du jour de
`sources-log.json` **directement à partir de `revue_de_presse`** (mêmes
champs, sans `id`) et régénère `sources.html` — aucune action manuelle.
**Jamais bloquant** : `[]` ou champ absent → aucun jour ajouté pour la
date du brief (comme le faisait la routine manuelle : « rien de notable
croisé aujourd'hui → section vide ce jour-là », jamais une entrée vide
forcée). Relancer le pipeline sur un brief déjà traité **remplace**
l'entrée du jour plutôt que de la dupliquer (idempotent, mêmes garanties
que le reste de la post-édition).

## Champ `graphique_dc_chart.serie` (utilisé par `scripts/edition/build_html.py`, pas la rédaction)

Composant `.dc-chart-box` — graphique en escalier pour une série
historique longue en complément d'un chiffre déjà cité dans
`indicateurs_kpi`/`.indicator-strip`, jamais pour le remplacer (voir
`docs/routine-prompt.md`, § « Graphique en escalier » pour la règle de
décision éditoriale complète : 5 points réels vérifiés minimum, jamais
forcé). **Avant le 15 septembre 2026, ce composant n'existait que via un
`<script>` JS écrit à la main par la routine manuelle** (voir
`archives/2026-08-21.html`/`archives/2026-08-24.html`, gardées comme
référence historique de ce à quoi le graphique doit ressembler) — jamais
porté dans la chaîne automatisée. Depuis, `build_html.py` rend le SVG
lui-même, côté serveur, de façon entièrement déterministe à partir de ce
champ : toutes les décisions éditoriales (unités, graduations, années
affichées sur l'axe X, points notables) doivent donc être posées ici, en
JSON, plutôt que dans un script à écrire.

`serie` (uniquement si `decision` = `"oui"`, sinon toujours `null`) :
```json
{
  "aria_label": "string — description accessible du <svg> (lu par un lecteur d'écran)",
  "lead": "string — texte d'intro juste avant le graphique",
  "caption": "string — texte juste après le graphique (source des données notamment)",
  "style": "escalier",
  "y_max": 1080,
  "y_gridlines": [
    {"valeur": 180, "label": "3 min"}
  ],
  "x_axis_years": [1947, 1960, 1974, 1991, 2007, 2019, 2026],
  "points": [
    {"annee": 1947, "valeur": 420, "tooltip": "1947 — 7 min avant minuit"},
    {"annee": 1991, "valeur": 1020, "tooltip": "...", "peak": true, "peak_label": "17 min — record de recul"},
    {"annee": 2026, "valeur": 85, "tooltip": "...", "last": true, "last_label": "85 s aujourd'hui"}
  ]
}
```
- `style` : optionnel, `"escalier"` (défaut, la valeur tient jusqu'au
  point suivant) ou `"ligne"` (segments droits entre les points, pour un
  cours qui évolue en continu : Bitcoin, indice boursier, matière
  première, change). `annee` accepte les décimales (`2025.5`).
- `points` : chronologique, valeur dans une unité fine et cohérente d'un
  point à l'autre (ex. secondes plutôt que minutes arrondies) — le
  graphique relie les points en escalier (la valeur tient jusqu'au point
  suivant, jamais d'interpolation continue), donc l'ordre fait le tracé.
- `y_gridlines`/`x_axis_years` : jamais tous les points/années si la série
  est longue (surcharge visuelle) — un sous-ensemble choisi à la main,
  même logique que l'original manuel.
- `peak`/`peak_label` : au plus un point marquant à mettre en avant en
  dehors du dernier (ex. un record) — optionnel.
- `last`/`last_label` : toujours sur le dernier point chronologique
  (`points[-1]`), jamais ailleurs — c'est lui qui reçoit le point
  agrandi (`is-highlight`) sur le graphique.
- `tooltip` : texte au survol de chaque point (élément SVG `<title>`),
  jamais vide.

## Champ `sujet.origine_prioritaire` (utilisé par `generate_post_edition.py`, pas la rédaction)

Ajouté le 19 septembre 2026, correctif root cause : `sujets-prioritaires.md`
accumulait des sujets déjà publiés mais jamais cochés (`- [ ]` au lieu de
`- [x]`), constaté sur plusieurs éditions depuis le changement d'architecture
du 14 septembre (ex. Taïwan le 14, ARENH le 16, neuropathies le 18). Cause :
« cocher la case après publication réussie » (Étape 0 de
`docs/routine-prompt.md`) était une consigne pour la routine interactive,
qui ne publie plus elle-même depuis le 14 septembre — elle s'arrête après
avoir déclenché le pipeline, bien avant la publication réelle. Aucun script
du pipeline (`generate_daily_edition.py`, `generate_post_edition.py`,
`generate_fallback_brief.py`) ne cochait quoi que ce soit à sa place :
personne ne le faisait plus, pour aucune édition (repli ou routine normale).

**Quand l'Étape 0 de `docs/routine-prompt.md` retient un sujet trouvé dans
`sujets-prioritaires.md`** (section registre du jour ou 🔥 Priorité absolue —
jamais quand le sujet vient de l'auto-sélection normale de l'Étape 1),
`origine_prioritaire` porte le texte **exact** de la ligne consommée, tel
qu'il apparaît dans le fichier après `- [ ] ` et avant le `[tag]` final s'il
y en a un (jamais reformulé, jamais raccourci — un texte approximatif
empêcherait le pipeline de retrouver la bonne ligne). `null` si le sujet
vient de l'auto-sélection normale (Étape 1) : rien à cocher dans ce cas.

**Ce champ ne doit jamais porter une ligne marquée `🔍`** (proposition
automatique de `generate_hot_topics.py` pas encore validée par l'utilisateur,
voir `docs/routine-prompt.md` § Étape 0) — une telle ligne n'est de toute
façon jamais un candidat valide pour l'Étape 0.

`generate_post_edition.py --publish`, une fois la publication réelle
confirmée (après `promote_to_real_repo()`), cherche cette ligne exacte dans
le vrai `sujets-prioritaires.md` et la coche (`- [ ] ` → `- [x] `) —
best-effort, jamais bloquant : si la ligne a été reformulée/supprimée à la
main entre la rédaction du brief et la publication, l'absence de
correspondance n'interrompt jamais `--publish`, juste un avertissement dans
les logs.

## Champ `sujet.origine_id` (identifiant du sujet de la file — le lien fiable)

Ajouté le 1er octobre 2026. La file de sujets est une donnée structurée (`data/sujets.json`,
source de vérité ; `sujets-prioritaires.md` en est la vue lisible, générée par
`scripts/edition/sujets.py` — voir `docs/ARCHITECTURE.md` § File éditoriale). Chaque sujet est un
**dossier** avec un **identifiant stable**, affiché dans la vue sous la ligne du sujet :

```
- [ ] La Chine peut-elle créer la prochaine pop culture mondiale ? [culture & géopolitique]
  <!-- id: culture-la-chine-peut-elle-creer-la-prochaine-pop-culture -->
  <!-- contexte: … ce qui se passe … -->
  <!-- rationnel: … pourquoi ce sujet, pourquoi l'issue est ouverte … -->
  <!-- mots-clés: pop culture chinoise ; Black Myth Wukong ; Ne Zha 2 ; soft power -->
```

**Quand l'Étape 0 retient un sujet de la file** (`python scripts/edition/sujets.py prochain` affiche
son dossier) :
- recopier dans `origine_id` l'identifiant **exact** lu dans le commentaire `<!-- id: … -->` (rien
  d'autre que l'identifiant) ; `null` si le sujet vient de l'auto-sélection normale ;
- **chercher les articles avec ses `mots-clés`** (puis d'autres si besoin) ;
- traiter son `contexte`, son `rationnel`, ses scénarios en brouillon et ses pistes de sources
  comme des **pistes à vérifier**, jamais comme des faits établis : aucun chiffre ni fait recopié
  sans confirmation par une recherche récente ;
- garder aussi `origine_prioritaire` (le titre du sujet) : il sert de repli si l'identifiant manque.
- si le dossier porte `donnees_graphique` (commentaire `<!-- données chiffrées: … -->`, relevé en tête de file par
  `enrich_sujets.py --donnees`, chaque soir pour le prochain sujet), c'est une **piste** pour
  `graphique_chiffres.barres` : re-vérifier chaque chiffre et chaque URL avant de s'en servir.

Pourquoi : le lien entre une édition publiée et sa ligne reposait sur une phrase recopiée ; un
caractère de différence (puce « - [ ] », tag final recopiés) et le sujet n'était jamais marqué publié,
revenait en tête de file et risquait d'être republié (« pop culture » le 26 septembre, « Bitcoin » le
1er octobre). Le pipeline marque désormais le sujet « publié » par son identifiant.

## Champ `sujet.point_de_depart` (dossier de départ du brief — inscrit par le code)

Ajouté le 1er octobre 2026. Quand le brief part d'un sujet de la file, le **dossier complet de ce
sujet, en JSON**, est son point de départ : `id`, `registre`, `titre`, `question`, `contexte`,
`rationnel`, `mots_cles`, `angle`, `a_verifier`, `scenarios_brouillon`, `echeance`,
`sources_pistes`, `dossier_incomplet`, etc. (`scripts/edition/sujets.py`, `dossier_json()`).

- **Donné au brief** : `generate_fallback_brief.py` choisit le sujet du jour et le donne au modèle en
  JSON ; la routine interactive l'obtient avec `python scripts/edition/sujets.py prochain --json`.
  Les `mots_cles` disent quoi chercher ; `contexte`, `rationnel`, `scenarios_brouillon` et
  `sources_pistes` sont des **pistes à vérifier**, jamais des faits établis.
- **Inscrit par le code** : après la génération du brief de secours, `ancrer_sur_le_sujet()` fixe
  `sujet.origine_id` (le modèle l'oublie ou le déforme parfois) puis inscrit `sujet.point_de_depart`.
  Pour un brief écrit par la routine : `python scripts/edition/sujets.py timbrer editorial-briefs/AAAA-MM-JJ.json`
  (idempotent ; sans effet si `origine_id` ne cite aucun sujet de la file).
- **Jamais vu par la rédaction** : `generate_daily_edition.build_user_prompt()` retire
  `sujet.point_de_depart` du brief avant de le donner au modèle de rédaction, qui ne s'appuie que sur
  les faits vérifiés (`faits_verifies`, `sources`…). Ne pas y recopier ce champ.

## Règles de validité (vérifiées par `generate_daily_edition.py`)

- `date` : format `AAAA-MM-JJ` valide.
- `sujet.question_posee` : non vide, ≤ 300 caractères.
- `scenarios_prospectifs` : exactement les 3 clés `favorable`/`stable`/
  `degrade`, chacune avec `probabilite_suggeree` entre 0 et 100 ; la somme
  des 3 n'est **pas** forcée à 100 par le brief (ajustement possible en
  rédaction), mais un écart de plus de 10 points au total déclenche un
  avertissement.
- `scenarios_prospectifs.*.reponse` : `oui` ou `non`, la réponse que ce scénario donne à `question_posee`.
- `pronostic` : voir `docs/regles-pronostic.md` ; contrôlé par `scripts/edition/pronostic.py`.
- `indicateurs_kpi` : entre 1 et 3 éléments (2 est la norme, voir règle de
  cohérence des KPI dans `docs/routine-prompt.md`). **`valeur` doit toujours
  contenir un chiffre réel** (ex. `"42 %"`, `"3,8 points de PIB"`, `"1re
  place mondiale"`) — jamais une tendance qualitative seule (`"en baisse
  continue"`, `"en forte augmentation"`) : ce n'est pas un choix de
  formulation, `generate_daily_edition.py` rejette maintenant tout
  indicateur dont `value` ne contient aucun chiffre et redemande un essai
  (voir l'incident du 28 septembre 2026, retour utilisateur — dérive
  constatée vers du qualitatif au fil du temps faute de contrainte
  vérifiée). Si le chiffre exact n'est pas trouvable, chercher un chiffre
  de substitution fiable (rang, comparaison chiffrée, ordre de grandeur
  sourcé) plutôt que d'abandonner la recherche pour une tendance vague.
- `sources` : au moins 1 élément ; chaque `id` référencé dans
  `faits_verifies[].sources` doit exister dans `sources`.
- `revue_de_presse` : **pas** de minimum, absent ou `[]` valide (à
  l'inverse de `sources` ci-dessus) — voir § dédié plus haut. **Depuis le
  10 octobre 2026** : un brief à `[]` n'est plus la fin de l'histoire. À la
  publication, `generate_post_edition.py` lance une recherche web dédiée
  (`scripts/edition/revue_de_presse.py`, 3 à 5 articles du jour, liens
  contrôlés, moins de 2 valables = rien) ; une revue encore vide laisse un
  avertissement `::warning::` dans le journal du workflow. Cause d'origine :
  le modèle du brief de repli laissait `[]` sans que rien ne relance la
  recherche (revues du 6, 9 et 10 octobre absentes).
- `sujet.complexite` : entier entre 1 et 5 (ajouté le 16 septembre 2026,
  voir § dédié plus haut).
- `encarts_decides.comprendre_box` : le nombre requis dépend de
  `sujet.complexite` (changement du 16 septembre 2026, ajusté le même
  jour dans l'après-midi — la version précédente forçait toujours
  exactement 2, quel que soit le sujet) :
  - `complexite` < 3 : **au moins 1 élément** (jamais 0).
  - `complexite` ≥ 3 : **exactement 2 éléments**.

  Que ce soit 1 ou 2, chaque élément doit porter sur un mécanisme
  réellement distinct du sujet — jamais deux angles du même — voir
  `docs/routine-prompt.md`, § « Encart Comprendre » pour la règle
  complète et le garde-fou anti contenu artificiel.

## Exemple

Voir `scripts/edition/fixtures/2026-09-20.json` — brief **fictif**, créé
uniquement pour tester la mécanique du prototype (Phase 1, point G.2 de
l'audit), pas une vraie édition. Déplacé le 20 septembre 2026 hors
d'`editorial-briefs/` (racine, où le pipeline de production va chercher
le brief réel du jour par date) : un brief-exemple fictif ne doit jamais
squatter ce chemin daté, au risque d'être publié pour de vrai à la place
d'une vraie recherche du jour — incident réel ce jour-là, voir
`docs/ARCHITECTURE.md`.

## Notre propre analyse d'un sujet (`data/analyses/<identifiant du sujet>.json`)

Ajouté le 30 décembre 2026 (prix des carburants). Quand nous avons fait et vérifié nos propres calculs, la presse ne les donne pas : le
modèle les écarterait. Le code les ajoute donc au brief (`generate_fallback_brief.ajouter_analyse`) : `faits` (marqués `analyse`, écrits
« selon nos calculs »), `sources`, `a_ne_pas_affirmer`, `recommandations_redaction`, et au besoin `graphique_chiffres`,
`graphique_dc_chart`, `scenarios_prospectifs` et `pronostic` (toujours, quand l'analyse a calculé des probabilités). La relecture les reçoit comme déjà vérifiés. La méthode et ses limites sont écrites dans `docs/analyses/`.
`graphique_dc_chart.serie.lignes` trace plusieurs courbes sur le même dessin (`nom`, `principale`, `points` : [année décimale, valeur]),
avec `y_min`, `y_max`, `y_gridlines`, `repere_y` et `x_axis_years`. Barres et courbe peuvent paraître ensemble.

## Champ `graphique_chiffres.barres` (utilisé par `scripts/edition/build_html.py`)

Graphique de repli en barres horizontales, rendu au même endroit que le graphique en escalier (juste après
`.indicator-strip`) quand `graphique_dc_chart.decision` est `non`. Il compare **3 à 6 chiffres réels, de même unité**,
déjà présents dans `faits_verifies` et les sources lues : jamais un chiffre inventé, jamais tiré de la mémoire du
modèle. Si le bloc est invalide (moins de 3 ou plus de 6 valeurs, valeur négative, texte manquant), il est silencieusement
omis, sans erreur.

`barres` (uniquement si `decision` = `"oui"`, sinon `null`) :
```json
{
  "aria_label": "string — description accessible du <svg>",
  "lead": "string — une phrase d'intro avant le graphique, qui dit ce qu'on compare",
  "caption": "string — source des chiffres (nom du média ou de l'institution et date)",
  "unite": "string — ex. « % », « M€ », « points », ou vide",
  "valeurs": [
    {"label": "string court", "valeur": 12.5, "affichage": "12,5 % (facultatif, sinon valeur + unité)", "mis_en_avant": false}
  ]
}
```
Au plus une valeur avec `mis_en_avant` à `true` (celle que le texte commente).

## Rappels d'articles précédents dans « Les faits »

Depuis le 4 octobre 2026, `build_html.py` insère automatiquement, après le 2ᵉ puis le 4ᵉ paragraphe de « Les faits »,
une ligne « Déjà abordé sur Scénario : titre (date) » avec lien, pour les deux premiers `articles_connexes` du brief
(ceux-ci doivent donc être classés du plus au moins pertinent, et chacun doit avoir un lien thématique réel avec le
sujet du jour). Aucun champ supplémentaire à renseigner.
