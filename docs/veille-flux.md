# Veille par flux : regrouper, prioriser, formuler la problématique

Script : `scripts/edition/veille_flux.py` · sources : `scripts/edition/veille_sources.py` (154 flux, un par ligne) · sortie : `data/veille-candidats.json` (non versionnée, régénérée à chaque passage).

## Les quatre étapes

| Étape | Ce qui se passe | Modèle ? |
|---|---|---|
| 1. Collecte | Lecture en parallèle des flux du registre. Une source en panne est listée dans `sources.en_panne`, jamais bloquante. Les promotions, quiz et horoscopes sont écartés. | non |
| 2. Regroupement | Les titres qui partagent assez de racines de mots forment un candidat ; une seconde passe rattache les titres dans une autre langue qui citent un même nom propre rare (Sánchez, Duterte…), sans réaction en chaîne. Les sujets déjà publiés sont écartés. | non |
| 3. Priorisation | Score sur 100 (tableau ci-dessous), tri, rang. | non |
| 4. Problématique | `--dossiers N` : pour les N meilleurs, le modèle décide si l'issue est ouverte (`retenu`), puis écrit l'accroche, la question, le contexte tiré des articles, les mots-clés et trois scénarios en brouillon. | oui, DeepSeek par défaut (`deepseek/deepseek-v4-flash`) |

## Score de priorité (0 à 100)

| Critère | Points | Mesure |
|---|---|---|
| couverture | 35 | nombre de médias indépendants (plafond 6) ; deux flux d'un même média comptent pour un, Google News ne compte pas |
| diversité | 10 | nombre de pays différents (plafond 4) |
| profondeur | 20 | une analyse de fond ou une source de recherche : plein pour grand futur et sciences, moitié pour les autres |
| fraîcheur | 10 | moins d'un jour : 10, deux : 7, trois : 4 (un sujet de fond ne descend pas sous 6) |
| adéquation | 15 | part des articles venant de sources classées dans le registre demandé (généralistes : un quart) |
| nouveauté | 10 | 10 moins 5 par édition déjà publiée sur le même thème dans les 14 derniers jours |

Un candidat n'est gardé que s'il est repris par au moins deux médias, ou s'il vient d'une source de fond. Les 15 thèmes surveillés (IA, Chine, Russie-Ukraine, Moyen-Orient, budget et social en France, climat et énergie…) sont dans `THEMES` ; ils servent au plafond de variété.

## Format JSON (`data/veille-candidats.json`)

```json
{
  "version": 1,
  "genere_le": "2026-11-30",
  "registre": "geopolitique",
  "sources": {"configurees": 58, "en_panne": [], "articles_lus": 1355},
  "poids_du_score": {"couverture": 35, "diversite": 10, "profondeur": 20, "fraicheur": 10, "adequation": 15, "nouveaute": 10},
  "candidats": [{
    "id": "spain-s-sanchez-resigns-as-socialist-party-leader",
    "rang": 1,
    "titre_brut": "Spain’s Sanchez resigns as Socialist Party leader…",
    "score": {"couverture": 35.0, "diversite": 10.0, "profondeur": 10.0, "fraicheur": 10, "adequation": 15.0, "nouveaute": 10, "total": 90.0},
    "theme": "politique-france | null",
    "saturation_theme": {"theme": "ia", "editions_14j": 4},
    "registres_probables": ["geopolitique"],
    "medias": ["BBC", "Le Monde"], "pays": ["FR", "GB"], "familles": ["actu", "fond"],
    "date_la_plus_recente": "2026-11-30T09:12:00+00:00",
    "articles": [{"source": "BBC World", "titre": "…", "lien": "https://…", "date": "…", "resume": "…"}],
    "dossier": null
  }],
  "deja_traites": [{"titre_brut": "…", "edition_existante": "Titre de l'édition déjà publiée"}]
}
```

Le champ `dossier` reste `null` tant que l'étape 4 n'a pas tourné. Une fois rempli :

```json
{
  "retenu": true,
  "motif_ecart": null,
  "accroche": "Espagne : la droite et l'extrême droite peuvent-elles gouverner ensemble ?",
  "question": "…en une phrase, avec l'horizon",
  "rationnel": "La question : … (commence toujours ainsi) puis pourquoi l'issue est ouverte, puis l'enjeu pour un lecteur français",
  "contexte": "3 à 5 phrases de faits tirés des articles",
  "mots_cles": ["4 à 8 requêtes"],
  "scenarios": {"favorable": "…", "stable": "…", "degrade": "…"},
  "a_verifier": "ce qu'il faut recouper avant rédaction",
  "horizon": "court | moyen | long",
  "registre": "geopolitique | france | economie | sciences | culture | sport | grand-futur"
}
```

Les champs `accroche`, `question`, `rationnel`, `contexte`, `mots_cles`, `scenarios` et `a_verifier` sont ceux d'une entrée de `data/sujets.json` : un dossier retenu s'y recopie tel quel. `valider_candidats()` contrôle la structure (trois scénarios, rationnel commençant par « La question », rangs croissants).

## Règles à garder

- Un dossier n'est qu'une piste : chaque fait se recoupe avant rédaction (`a_verifier`). Aucun chiffre n'est inventé par le modèle : il n'utilise que les articles fournis.
- Le contrôle de doublon du brief (`controle_doublon.py`) reste la dernière barrière, quelle que soit la source du sujet.
- Flux écartés après essai (30 novembre 2026) : Les Échos, TechCrunch, Reuters, Reddit, La Croix, L'Équipe, Eurostat, INSEE, AIE, FMI, OCDE (blocage ou erreur) ; Bruegel (figé depuis 100 jours). Réessayer de temps en temps : un flux bloqué peut rouvrir.
- Ajouter un flux : une ligne dans `veille_sources.py` (nom | url | famille | registres | langue | pays), puis lancer le test `test_veille_flux.py`.

## Alimentation automatique de la file (depuis le 30 novembre 2026)

Script : `scripts/edition/alimenter_depuis_flux.py`, lancé par `hot-topics.yml` (déclenchement externe inchangé). Il remplace la recherche web et les tendances Google, que l'ancien script utilisait pour trouver les sujets : **un sujet n'entre plus dans la file que s'il vient d'articles de médias de `veille_sources.py`.**

Pour chacun des six registres (le « grand futur » est abandonné) : lecture des flux du registre, classement (score ci-dessus), dossier du modèle pour les 8 meilleurs, puis six portes écrites en code. Aucune validation humaine : un sujet qui passe les portes est inséré « validé » **en tête** de sa section (il passe donc avant les anciens sujets, qui restent dessous). Le mardi n'a pas de file propre : après les suggestions de lecteurs (carte blanche), il prend un sujet d'une section d'actualité, en rotation d'une semaine à l'autre (économie, France, géopolitique, sciences : `MARDI_ROTATION` dans `sujets.py`).

| Porte | Refuse si… |
|---|---|
| 1. Sources | moins de deux médias indépendants (une source de fond suffit en sciences et grand futur) ; moins de deux adresses d'articles distinctes |
| 2. Enjeu | le modèle juge l'issue non ouverte ; note d'enjeu inférieure à 4 sur 5 ; sujet d'un autre registre ; horizon court pour le grand futur |
| 3. Dossier | accroche hors de 30-130 caractères ; contexte sous 250 caractères ou sans au moins deux chiffres ou dates ; rationnel ne commençant pas par « La question : » ; moins de 4 mots-clés ; trois scénarios non tous remplis |
| 4. Doublon | titre proche d'une édition publiée ou d'un sujet déjà en file ; même article de départ déjà utilisé dans ce passage |
| 5. Variété | le thème (IA, Chine, budget…) compte déjà 2 éditions sur 14 jours ou sujets en attente |
| 6. Stock | la section a déjà 8 sujets issus des flux en attente ; au plus 2 ajouts par registre et par passage |

### Retrouver d'où vient un sujet

- **Dans la file** : le champ « note » du sujet commence par « Origine : flux RSS du… » et donne les médias, les pays, le score, le titre d'origine et les adresses des articles de départ. Les `sources` du sujet sont ces mêmes articles.
- **Pour chaque décision** : `data/veille-candidats.json` liste, à chaque passage, tous les candidats examinés avec leur décision (ajouté ou écarté) et le motif de la porte qui les a arrêtés.

### Ce qui n'est plus utilisé pour trouver un sujet

La recherche web générale et Google Trends. La recherche web ne sert plus qu'à vérifier les faits d'un sujet déjà retenu (routine du matin et brief de secours). Si la file n'a aucun sujet éligible, le brief de secours reçoit uniquement des candidats issus des flux.

### Suivre le remplacement des anciens sujets par ceux des flux

`python3 scripts/edition/sujets.py prochains` liste les 7 prochains jours, le sujet que la routine prendrait et son origine (`flux` ou `ancien`). La même liste est dans `data/veille-candidats.json` (champ `prochains_sujets`) et dans l'issue récapitulative de chaque passage. Les sujets des flux sont insérés en tête de leur section : ils passent donc avant les anciens, qui servent seulement quand une section n'a plus de sujet des flux.
