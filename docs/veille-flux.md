# Veille par flux : capter, classer, puis déterminer le domaine

Scripts : `scripts/edition/veille_flux.py` (lecture, regroupement, classement, dossier) et `scripts/edition/alimenter_depuis_flux.py` (portes et insertion dans la file). Sources : `scripts/edition/veille_sources.py` (246 flux, un par ligne). Trace : `data/veille-candidats.json`, réécrit à chaque passage.

## La méthode, dans l'ordre

| Étape | Ce qui se passe | Modèle ? |
|---|---|---|
| 1. Capter | Les 246 flux sont lus ensemble, **tous domaines mélangés**. Une source en panne est notée dans `sources.en_panne`, jamais bloquante. Les promotions, quiz et horoscopes sont écartés. | non |
| 2. Regrouper | Les titres qui partagent assez de racines de mots forment un sujet (prudent : en cas de doute, on ne réunit pas). Les sujets déjà publiés sont écartés. | non |
| 2 bis. Réunir les mêmes événements | Les 80 meilleurs sujets sont donnés au modèle, qui réunit ceux qui racontent **le même événement** (par exemple huit sujets sur le résultat d'une même élection, en français et en anglais). Seuls les regroupements sont acceptés (identifiants inconnus ou répétés ignorés, taille limitée) ; le score est recalculé sur le groupe réuni. Les réunions sont tracées dans `fusions_du_modele`. | oui |
| 3. Classer | **Un seul classement, sans domaine**, par score sur 100 (tableau ci-dessous). Les 60 meilleurs sont examinés (40 jusqu'au 13 décembre). **Places France** (24 décembre 2026) : jusqu'à 20 sujets français de plus, repris par au moins deux médias, dès un score de 45 (le classement général demande environ 60). | non |
| 4. Déterminer le domaine et écrire le dossier | Pour chaque sujet, le modèle décide d'abord de son **domaine d'après le contenu** (géopolitique, France, économie, sciences, culture, sport, ou aucun), puis si l'issue est ouverte, puis écrit la question, le contexte tiré des articles, les mots-clés et trois scénarios en brouillon. Il reçoit aussi les titres de la file, des éditions publiées et des sujets retirés, et renseigne `doublon_de` s'il reconnaît un sujet déjà connu. Par lots de 12 ; un sujet oublié est redemandé une fois. | oui, DeepSeek (`deepseek/deepseek-v4-flash`) |
| 5. Portes | Six portes écrites en code (ci-dessous). | non |
| 6. Insérer | Le sujet est inséré « validé », en tête de la section de SON domaine, avec sa provenance. | non |

Les rubriques des flux (« Le Monde — international », « Le Monde — sport »…) ne décident **pas** du domaine : elles sont seulement un indice donné au modèle (`registres_probables`), souvent faux.

## Score de priorité (0 à 100, sans domaine)

| Critère | Points | Mesure |
|---|---|---|
| couverture | 40 | nombre de médias indépendants (plafond 6) ; deux flux d'un même média comptent pour un, Google News ne compte pas |
| diversité | 10 | nombre de pays différents (plafond 4) |
| profondeur | 20 | au moins une analyse de fond ou une source de recherche |
| fraîcheur | 15 | moins d'un jour : 15, deux : 10, trois : 6 (un sujet de fond ne descend pas sous 9) |
| nouveauté | 15 | 15 moins 7 par édition déjà publiée sur le même thème dans les 14 derniers jours |

Un candidat n'est gardé que s'il est repris par au moins deux médias, ou s'il vient d'une source de fond.

## Importance de 1 à 5 (ajoutée le 7 décembre 2026)

Pour chaque sujet examiné, le modèle donne une **importance de 1 à 5** (`dossier.importance`), indépendante de la facilité d'en faire un scénario : 5 = événement majeur (attentat de masse, guerre qui bascule, crise financière), 4 = important, 3 = notable, 2 = secondaire, 1 = anecdote (un chien écrasé vaut 1). Elle est affichée sur la page « L'actualité ».

- **Importance 4 ou 5 : une problématique est obligatoire.** Si le modèle écarte un tel sujet, il est redemandé une fois avec la consigne de trouver les suites à issue ouverte (décision attendue, seuil, échéance) et un domaine (jamais « aucun »). Ces sujets sont traités **en premier**, ne sont pas arrêtés par l'enjeu mesurable (porte 2), le thème déjà présent (porte 5) ni les plafonds de stock et de rythme (porte 6) ; garde-fou : `MAX_FORCES_PAR_PASSAGE` (6) par passage. Restent opposables : au moins deux médias, dossier complet, doublon.
- **Importance 3 : on se force.** Enjeu minimum 2 au lieu de 4 (`NOTE_ENJEU_MIN_IMPORTANCE_3`) ; les plafonds de rythme et de thème s'appliquent.
- **Importance 1 ou 2** : règles inchangées.
- Le journal du workflow indique l'importance de chaque sujet examiné.
- Limite connue : un sujet d'importance 4-5 dont le dossier reste incomplet (moins de deux chiffres ou dates) est encore écarté, avec le motif « porte 3 ».
- **Domaine** : la page range chaque actualité dans l'une des sept matières du site ; un sujet sans rubrique reçoit la plus proche (DeepSeek), jamais « Autres actualités ».

## Pas de nouvel appel payant sur ce qui est déjà connu

- **Veille** : un sujet déjà examiné au passage précédent (même identifiant dans `data/veille-candidats.json`, dossier avec importance) garde son dossier ; le modèle n'est pas redemandé. Les portes, elles, sont toujours rejouées (doublons, stock, thème). Le journal indique « N dossier(s) repris du passage précédent ».
- **Page « L'actualité »** : seuls les sujets du jour passent par le modèle (traduction, rubrique, résumé, relecture). Les jours précédents sont figés. Un sujet déjà montré un jour précédent n'est pas répété.
- Reste un seul petit appel quotidien, le regroupement des mêmes événements (environ 0,0003 $).

## Les six portes

| Porte | Refuse si… |
|---|---|
| 1. Sources | moins de deux médias indépendants (une source de fond suffit en sciences) ; moins de deux adresses d'articles distinctes |
| 2. Domaine et enjeu | le modèle ne range le sujet dans aucun de nos domaines ; issue non ouverte ; note d'enjeu inférieure à 4 sur 5 |
| 3. Dossier | accroche hors de 30-130 caractères ; contexte sous 250 caractères ou sans au moins deux chiffres ou dates ; rationnel ne commençant pas par « La question : » ; moins de 4 vrais mots-clés (un texte est découpé proprement, jamais en lettres) ; trois scénarios non tous remplis |
| 4. Doublon | le modèle signale un doublon (`doublon_de`, vérifié : le titre cité doit exister) ; titre proche d'une édition publiée ou d'un sujet connu ; **au moins 3 mots-clés identiques** ou **un même article de départ** qu'un sujet connu ; un sujet accepté dans ce passage sert de référence aux suivants |
| 5. Variété | le thème (IA, Chine, budget…) compte déjà 2 éditions sur 14 jours ou sujets en attente |
| 6. Stock et rythme | la section a déjà 8 sujets issus des flux en attente ; au plus 2 ajouts par domaine et par passage (un plafond de rythme, pas une façon de choisir) |

Aucune validation humaine : un sujet qui passe les portes est inséré « validé ».

## Retrouver d'où vient un sujet

- **Dans la file** : le champ « note » commence par « Origine : flux RSS du… » et donne les médias, les pays, le score, le titre d'origine et les adresses des articles de départ. Les `sources` du sujet sont ces mêmes articles.
- **Pour chaque décision** : `data/veille-candidats.json` contient le classement du jour avec, pour chaque sujet, ses articles de départ, son domaine (`domaine`), son dossier, sa décision (`decision`) et le motif de la porte qui l'a arrêté (`motif`).

## Format JSON (`data/veille-candidats.json`)

```json
{
  "version": 1,
  "genere_le": "2026-11-30",
  "sources": {"configurees": 246, "en_panne": [], "articles_lus": 2785},
  "fusions_du_modele": [["L’Espagne renoue avec l’extrême droite…", "Spain's Sanchez resigns…"]],
  "prochains_sujets": [{"date": "2026-12-01", "jour": "mardi", "section": "economie", "titre": "…", "origine": "flux"}],
  "candidats": [{
    "id": "duterte-s-icc-trial-is-a-moment-of-reckoning",
    "rang": 3,
    "titre_brut": "Duterte’s ICC trial is a moment of reckoning for families…",
    "score": {"couverture": 40.0, "diversite": 10.0, "profondeur": 0, "fraicheur": 15, "nouveaute": 15, "total": 80.0},
    "theme": null,
    "saturation_theme": {"theme": null, "editions_14j": 0},
    "registres_probables": ["geopolitique"],
    "medias": ["BBC", "Le Monde"], "pays": ["FR", "GB"], "familles": ["actu"],
    "date_la_plus_recente": "2026-11-30T09:12:00+00:00",
    "articles": [{"source": "BBC World", "titre": "…", "lien": "https://…", "resume": "…", "image": "https://… (photo jointe par le flux, si présente)"}],
    "dossier": {
      "registre": "geopolitique",
      "retenu": true, "motif_ecart": null, "note_enjeu": 4, "doublon_de": null,
      "accroche": "…", "question": "…",
      "rationnel": "La question : … (commence toujours ainsi)",
      "contexte": "3 à 5 phrases de faits tirés des articles",
      "mots_cles": ["4 à 8 requêtes"],
      "scenarios": {"favorable": "…", "stable": "…", "degrade": "…"},
      "a_verifier": "ce qu'il faut recouper avant rédaction", "horizon": "court | moyen | long"
    },
    "decision": "ajouté | écarté", "motif": "porte 5 : thème « ia » déjà présent 2 fois…", "domaine": "geopolitique"
  }],
  "deja_traites": [{"titre_brut": "…", "edition_existante": "Titre de l'édition déjà publiée"}]
}
```

Les champs `accroche`, `question`, `rationnel`, `contexte`, `mots_cles`, `scenarios` et `a_verifier` sont ceux d'une entrée de `data/sujets.json`. `valider_candidats()` contrôle la structure (trois scénarios, rationnel commençant par « La question », rangs croissants).

## Péremption (depuis le 1er décembre 2026)

Un sujet des flux validé mais **non traité depuis plus de 14 jours** repasse automatiquement « à valider » à chaque passage du workflow (`perimer()` dans `alimenter_depuis_flux.py`) : l'actualité qui l'a fait naître est probablement dépassée (cas du rugby). La routine ne le prend plus ; il reste visible sur la page de la file, où l'on peut le valider de nouveau ou le retirer. Sa note indique la date et la raison. Ne sont jamais touchés : les anciens sujets, les sujets publiés, ceux déjà « à valider ». Le délai est `PEREMPTION_JOURS`.

## Le mardi

Il n'y a plus de « grand futur ». Le mardi prend d'abord une suggestion de lecteur (carte blanche), sinon un sujet d'une section d'actualité en rotation d'une semaine à l'autre (économie, France, géopolitique, sciences : `MARDI_ROTATION` dans `sujets.py`), puis la suivante si elle est vide.

## Suivre le remplacement des anciens sujets par ceux des flux

`python3 scripts/edition/sujets.py prochains` liste les 7 prochains jours, le sujet que la routine prendrait et son origine (`flux` ou `ancien`). La même liste est dans `data/veille-candidats.json` (`prochains_sujets`) et dans l'issue récapitulative de chaque passage. Les sujets des flux sont insérés en tête de leur section : ils passent donc avant les anciens, qui servent seulement quand une section n'a plus de sujet des flux.

## Règles à garder

- Un dossier n'est qu'une piste : chaque fait se recoupe avant rédaction. Le modèle n'utilise que les articles fournis et n'invente aucun chiffre.
- La recherche web ne sert plus à trouver un sujet, seulement à vérifier les faits d'un sujet retenu. Le contrôle de doublon du brief (`controle_doublon.py`) reste la dernière barrière.
- Flux écartés après essai (30 novembre 2026) : Les Échos, TechCrunch, Reuters, Reddit, La Croix, L'Équipe, Eurostat, INSEE, AIE, FMI, OCDE (blocage ou erreur) ; Bruegel (figé depuis 100 jours). Réessayer de temps en temps.
- Ajouter un flux : une ligne dans `veille_sources.py` (nom | url | famille | registres | langue | pays), puis lancer `test_veille_flux.py`. Les « registres » du flux ne sont qu'un indice.

## Page publique « L'actualité » (`actualite.html`)

Ajoutée le 6 décembre 2026, à la demande du propriétaire : les sujets détectés alimentent une page d'actualité publique, qui annonce aussi les sept prochains jours de Scénario.

- **Script** : `scripts/edition/actualite.py`, lancé dans `hot-topics.yml` juste après `alimenter_depuis_flux.py` (un échec n'arrête jamais l'alimentation de la file). Gabarit : `scripts/edition/actualite_gabarit.html` (même cadre que « Le projet »).
- **Modèles** : DeepSeek (`deepseek/deepseek-v4-flash`) rédige, pour chaque sujet, un titre français et un résumé « En clair » de deux phrases (260 caractères au plus) à partir des seuls titres d'articles de la veille ; Gemini (`google/gemini-3.7-flash`) relit chaque explication et la refuse si elle ajoute un fait, un chiffre ou un jugement absent des titres, ou si elle parle d'un autre événement. Une nouvelle tentative est faite avec la raison du refus, puis une troisième en une seule phrase prudente. Les extraits d'articles (début du texte de chaque média, gardés dans `data/veille-candidats.json`) comptent comme source, au même titre que les titres. **Toute carte doit porter un résumé** : si les trois essais échouent, la carte reprend l'extrait du média coupé à la fin d'une phrase (`resume_source`), à défaut le contexte écrit par la veille ; ce résumé de secours est retenté au passage suivant du même jour. Aucune recherche web. Une explication déjà validée est conservée tant que les articles du sujet sont les mêmes. Sans clé OpenRouter, ou avec `--sans-modele`, la page se génère sans résumés nouveaux.
- **Tout en français** : les titres de presse en anglais sont traduits par DeepSeek (titre seul, sans rien ajouter) avant l'étape des explications ; une traduction encore anglaise est refusée et le titre de presse reste.
- **Articles du sujet** : la veille regroupe parfois deux événements sans rapport. Seuls les articles qui partagent un mot significatif avec le titre du sujet sont gardés (liens et explication) ; sinon la carte n'affiche aucun lien.
- **Ce qui est publié** : tout ce que la veille a détecté (retenu ou écarté). Chaque nouvelle a une zone (France ou Monde) et un domaine (Politique, Économie, Société, Sciences, Tech, Culture, Sport), choix du propriétaire du 25 décembre 2026 ; France et Monde réunis font le total de la météo. Un sujet déjà montré un jour précédent n'est pas répété.
- **Historique** : `data/actualite.json` garde les 7 derniers jours (le fichier de la veille ne garde que le dernier passage). Un sujet déjà montré un jour précédent n'est pas répété.
- **Objectif de la page** : pour chaque sujet du moment, dire si Scénario le couvre, et quand. Chaque carte porte un verdict :
  - **Sur Scénario · publié** : doublon (porte 4) d'une édition publiée ; date et bouton vers l'édition, retrouvés dans `archives.html`.
  - **Sur Scénario · prévu le …** : sujet ajouté à la file ou doublon d'un sujet programmé ; le jour vient de `prochains_sujets`. Une fois le jour passé, il devient « publié » (calculé à l'affichage).
  - **Sur Scénario · à venir** : sujet connu de la file, jour pas encore fixé.
  - **Nouveau développement · pas encore de scénario** : l'édition trouvée date de plus de 30 jours (`ANCIENNETE_MAX`, compté depuis le jour de l'actualité). Elle n'est plus présentée comme « le scénario de cette actualité » ; un lien discret « Relire cette édition » reste proposé, sans le titre. Décision du propriétaire du 7 décembre 2026.
  - **Pas de scénario pour l'instant** : porte 2 (fait sans question ouverte), porte 5 (thème déjà très présent) ou porte 6 (programme complet), avec la raison en clair.
  La liste n'est pas séparée par statut : toutes les actualités sont affichées jour par jour, chacune avec son drapeau. Un filtre à trois boutons (Toutes / Avec scénario / Sans scénario) et une liste de domaines, avec un compteur, permettent de restreindre l'affichage. Cartes d'un jour triées par importance (5 à 1) puis par heure ; huit cartes visibles par jour (`MAX_PAR_JOUR`), les autres sont repliées sous « Voir les N autres actualités du jour » (le filtre les ouvre). Chaque carte a une ancre `#n-<identifiant>`.
- **Présentation (refonte du 7 décembre 2026, revue UX)** : deux niveaux seulement. « Sur Scénario » : cartes avec une ligne d'état discrète (point de couleur et libellé : « Scénario publié · 2 décembre », « Scénario prévu le … », « Scénario en préparation ») puis la question, en lien quand l'édition existe. « Le reste de l'actualité » : liste compacte à filets fins, sans aucun bandeau (on ne signale que ce qui existe). Filtre par domaine en puces (l'état est gardé dans l'adresse, `?domaine=…`) ; compteur « 44 actualités, dont 6 sur Scénario », puis « 10 sur 44 actualités ». Une ancre vers une carte repliée ouvre le repli et place la carte sous l'en-tête.
- **« À la une »** : un sujet mis en avant (`une`), choisi par l'importance (note de la veille, ou sujet couvert par Scénario). Pour imposer un sujet, écrire son identifiant dans `data/actualite-une.json` : `{"id": "…"}`.
- **Export pour d'autres usages** : `data/actualites.json`, liste à plat (id, titre, domaine, date, résumé, source, une, importance, scenario_existe, scenario_url, scenario_statut, scenario_date).
- **Menu et plan du site** : lien « Actualité » après « Accueil » (`scripts/seo/add_actualite_nav.py`, idempotent, éditions passées non touchées) ; date mise à jour dans `sitemap.xml` à chaque passage.
- **Accueil et flux RSS** (`scripts/edition/actualite_diffusion.py`, appelé par `actualite.py` et par `build_html.py`) : encadré « L'actualité » juste après « À venir » (les 3 actualités les plus importantes du jour, avec résumé, rubriques variées ; jamais « pas de scénario » ; absent s'il manque de matière) ; flux `feed-actualite.xml`, une entrée par jour (la plus importante, résumé confirmé de préférence), lien `actualite.html#n-<id>`, identifiant `actualite-<id>`. Flux distinct de `feed.xml` (éditions) et de `podcast.xml`, qui ne sont pas modifiés.
- **Tests** : `scripts/edition/test_actualite.py` et `test_actualite_diffusion.py` (contrôle `edition-checks.yml`).
- **À régler par le propriétaire** : changer le nombre de sujets affichés (`MAX_PAR_JOUR`, `MAX_JOUR_ANCIEN`) ou autoriser les titres anglais est une décision éditoriale.

## Photos de la page « L'actualité » (depuis le 7 décembre 2026)

- La veille garde l'image que le média joint à chaque article dans son flux (`media:content`, `media:thumbnail` ou `enclosure` de type image) : champ `image` de l'article.
- `scripts/edition/actualite.py` prend la première image d'un article du sujet. À défaut, il lit l'image d'aperçu (og:image) du premier article, comme la revue de presse (`press_images.py`), au plus 30 pages par passage. Un sujet déjà traité reprend l'image de son édition.
- L'image reste un lien vers le média, jamais copiée chez nous ; le nom du média est écrit sur la photo (« Photo : Le Monde »). Une image qui ne se charge pas disparaît, la carte reste lisible.


## Sources du monde (ajout du 9 décembre 2026)
- 35 flux ajoutés : Europe (Royaume-Uni, Irlande, Pays-Bas, Italie, Espagne, Pologne, Ukraine, Belgique, Suisse), Asie (Corée du Sud, Singapour, Inde, Pakistan, Thaïlande, Philippines, Hong Kong), Océanie, Israël, Afrique du Sud, Canada, Argentine.
- Seuls les flux en **français ou en anglais** sont retenus : le regroupement des sujets compare des racines de mots, il ne relie pas un titre allemand, espagnol ou italien à un titre français. Les grands titres de ces pays (Spiegel, Tagesschau, El País, ANSA…) répondent bien mais resteraient isolés ; ils ne sont donc pas ajoutés.
- Écartés après essai : Xinhua et Global Times (vides ou figés), China Daily, Taipei Times, Focus Taiwan, Jakarta Post, Vietnam News, Swissinfo, Irish Times, Le Soir, Times of Israel, AP, CBC, The Independent, Le Temps, Middle East Eye, Korea Herald (blocage, erreur ou flux illisible), Nikkei Asia (articles sans date).
- Liste du propriétaire (tech, numérique, économie) : 23 flux ajoutés après essai. Non repris car déjà présents : Ars Technica, Wired, Hacker News, The Verge, BBC, Guardian, Al Jazeera, Deutsche Welle, Mediapart, ScienceDaily. Non repris car redondants (même média déjà lu en français) : France 24, RFI et Le Monde en anglais. Non repris car trop pauvres ou indisponibles : Mashable (erreur), Economist business (3 articles), France 24 business-tech (4), Smashing Magazine (2), Cloudflare Blog (4), Techmeme (agrégateur des mêmes titres), Lifehacker (conseils pratiques).
- Anthropic : pas de flux officiel pour sa page d'actualités (toutes les adresses d'essai répondent par une erreur). Seul le blog de Claude (`claude.com/blog/rss.xml`) a un flux ; il est ajouté. Écartés : un flux fabriqué par un tiers sur GitHub (vide ou à 3 articles, fragile) et la page d'état du service (pannes, pas des actualités).
- Google Actualités (9 décembre 2026) : les deux flux par mots-clés « culture » et « sciences » étaient en panne ou vides. Ils sont remplacés par les rubriques officielles Divertissement et Science, et les rubriques Monde, France et Technologie s'y ajoutent (5 → 8 flux ; économie, sport et la une restent). Les versions par pays en anglais ne sont pas ajoutées : Google reprend les titres d'autres médias, de sorte que trop de rubriques compteraient deux fois les mêmes articles.
- Blogs d'opinion et d'analyse (10 décembre 2026, liste du propriétaire) : 4 flux ajoutés (Les Crises, Slate.fr, Eurotopics, blogs du Monde diplomatique). Non repris : AgoraVox (l'adresse renvoie une page web, pas un flux), Grisebouille (adresse introuvable), Bouletcorp (accès refusé), Pepper&Carrot (flux vide ; et ces blogs de bande dessinée ne contiennent pas d'actualité à regrouper). Les Crises publie parfois des appels aux dons et des revues de presse : ils sont écartés par le filtre de bruit (« appel aux dons », « revue de presse du »).
- Économie, politiques publiques, politique et idées (10 décembre 2026, liste du propriétaire) : 11 flux ajoutés (Alternatives Économiques, Le Monde diplomatique, Vie-publique actualités et lois, Politis, Regards, Usbek & Rica, Public Sénat, LCP, The Intercept, Jacobin). Vie-publique répondait compressé sans qu'on l'ait demandé : l'analyseur sait maintenant décompresser. Déjà présents : La Tribune, BFM Business, Mediapart, The Conversation, France Culture, Project Syndicate, Foreign Policy, Financial Times (une autre adresse). Non repris, après essai : Les Échos, La Tribune (seconde adresse), L'Opinion, Reuters, L'Informé, La Lettre, Off Investigation (accès refusé, souvent par abonnement), Économie.gouv.fr (adresse introuvable), BNP Paribas (page d'index et non un flux), Vox (flux vide). Le Canard enchaîné et Charlie Hebdo n'ont pas de flux officiel.
- Presse d'enquête, critique des médias, tech et libertés (10 décembre 2026, liste du propriétaire) : 15 flux ajoutés (Disclose, Blast, Reflets.info, StreetPress, Les Jours, Basta!, Acrimed, Arrêt sur images, La Quadrature du Net, Bortzmeyer, Ploum.net, Sebsauvage, ProPublica, 404 Media, Schneier). Les titres qui publient peu (blogs, enquêtes au long cours) sont en famille « fond » : leurs articles restent 30 jours dans la veille au lieu de 3. Non repris : Reporterre (déjà lu par une autre adresse) et Framablog (injoignable depuis le serveur d'essai ; à rajouter si l'adresse répond depuis les actions). Les liens en vrac de Sebsauvage sont un agrégateur : à surveiller s'ils apportent du bruit.

## Champ `a_lire`

Une adresse par média (douze au plus) pour chaque sujet. Le public voit trois liens ; le Décryptage lit toutes ces adresses, car certains médias refusent les lecteurs automatiques.
