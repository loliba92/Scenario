# Le style de Scénario

Décision du propriétaire, 30 décembre 2026 : « C'est notre stratégie d'avoir un vrai style. » Toute image et toute vidéo qui part sur les
réseaux se reconnaît au premier regard. C'est le style du site : celui d'un journal.

Un seul fichier le contient : `scripts/social/charte.py`. On n'écrit jamais une couleur, une police ou une signature ailleurs. Pour changer le
style, on change ce fichier, et tout suit.

## Les huit règles

La première carte d'un scénario ou d'un décryptage, et les nouvelles, ont leur propre règle, plus bas.

1. **Fond blanc**, comme le site. Ni crème, ni fond noir, ni dégradé, ni voile sombre sur la photo.
2. **Une grande photo, bord à bord, tout en haut.** Rien n'est posé dessus. Elle prend toute la place que le texte laisse, donc jamais de vide. Un visage reste entier.
3. **Le filet noir** sous la photo. Dans un carrousel ou une vidéo, il se remplit d'ocre à mesure qu'on avance.
4. **L'étiquette ocre** : « Monde · Politique », « Le contexte », « Notre réponse ». Pour une nouvelle, le temps suit, au trait : « Inquiétant ».
5. **Le titre en Archivo, gras et resserré**, noir, très grand. C'est lui qu'on lit d'abord.
6. **Une ou deux phrases entières** dessous, qui ajoutent un fait. Jamais coupées.
7. **La signature, en bas** : la date du jour à gauche, « Scénario » en grand à droite, puis la flèche ronde ocre s'il y a une carte après.
8. **Ni source ni crédit sur l'image** (demande du propriétaire). Les auteurs des photos sont cités à la fin du texte de la publication.

Jamais de texte écrit sur une photo (sauf la première carte et les nouvelles), de cadre ni d'émoji.

## La première carte (31 décembre 2026)

Scénario du jour et décryptages : la photo remplit toute la carte, une ombre progressive monte du bas, et le titre seul est écrit dessus, en blanc,
très grand (`charte.couverture`). Pas de sous-titre. Un visage reste au-dessus du titre. Pour un scénario, le titre est la question courte de l'accueil.

C'est **l'image unique** de l'édition : la lettre, le partage de la page et les réseaux prennent la même. Elle est faite une seule fois, à la parution
(`generate_post_edition.generate_instagram_image`), puis reprise par `reseaux.ajouter_edition`. Ne jamais en refaire une autre à côté.

Les cartes suivantes gardent le fond blanc, avec très peu à lire : un gros titre et **une seule phrase courte**.

## Les nouvelles (31 décembre 2026)

Le titre et son étiquette sont écrits **dans la photo**, en blanc, sur une ombre progressive ; dessous, sur blanc, l'explication seule (`charte.image(dedans=True)`).
Vaut pour les nouvelles envoyées seules et celles des carrousels du soir et du dimanche. La photo garde au moins la moitié de sa hauteur sans texte, et un
visage reste au-dessus du titre (`AJUSTER`). Un décès garde la présentation sobre : photo en noir et blanc, titre noir sur blanc. Les cartes explicatives aussi restent sur blanc.

## Les couleurs

| Rôle | Couleur |
| --- | --- |
| Fond | blanc `#ffffff` |
| Titre, filet | noir `#121212` |
| Textes secondaires | gris `#595959` |
| Filets fins | gris clair `#d8d8d8` |
| Étiquettes, réponse, « rio » | ocre `#99600b` |
| Avancement, flèche, soleil | ocre clair `#b8781a` |

Polices : Archivo partout ; Fraunces seulement pour le nom « Scénario ». Ce sont les fichiers du site (`assets/polices/`).

## Qui s'en sert

| Publication | Programme |
| --- | --- |
| Nouvelles, scénario du jour, décryptages, podcast | `generate_actualite_image.py` |
| Météo de l'actu en carrousel | `generate_meteo_pub.py` |
| « On rembobine » du dimanche | `scripts/edition/carrousel.py` |
| Reel du soir | `generate_meteo_reel.py` |

Décès : même image, photo en noir et blanc, les années à la place de l'étiquette.

## Le Reel du soir

En bas de la vidéo, la signature est sur une bande noire qui va jusqu'au bord : Instagram et Facebook y écrivent le nom du compte et la légende, en blanc. Jamais de blanc vide à cet endroit. À chaque battement fort, la photo saute vers nous : le « boum » doit se voir (demande du propriétaire). Il s'ouvre comme un film : « Scénario présente » (« rio » en doré), la photo de la nouvelle la plus forte entre deux bandes noires, qui s'ouvrent sur le premier « boum », avant deux secondes. La photo est visible dès la première image, parce que les réseaux en font la vignette.
Plus de ciel d'orage en ouverture : le 25 décembre, 82 % des gens partaient dès les premières secondes.

## Le film du dimanche : « La semaine en six verbes »

Chaque belle nouvelle de Monde & Culture devient un verbe (Réparer, Croire, Transmettre…), écrit en très grand : d'abord sur un geste filmé en plein écran, puis sous la vraie photo de la nouvelle, avec le pays et une légende d'une phrase. `scripts/social/film.py`, décors et musiques dans `assets/social/films/decor.json`.
- « Scénario présente » sur fond noir, deux plans entre des bandes noires avec le titre, puis le premier geste remplit l'écran quand le grand thème de la musique commence. Par verbe : le geste pendant une seconde et demie, puis la nouvelle pendant cinq secondes et demie ; chaque changement tombe sur une note.
- La légende apprend un détail précis (un âge, une date, un nombre, un objet), jamais une généralité : 105 caractères au plus, écrite d'après le texte des articles et non d'après leurs extraits (remarque du propriétaire, 1er janvier 2027).
- Les gestes sont une réserve choisie à la main (`gestes` dans `decor.json`), chacun avec ses verbes ; Claude ne peut prendre que ces verbes. Pour en ajouter un : une vidéo verticale libre de Pexels, regardée au moment exact où elle sera montrée. Jamais de lieu ni de légende dessus : personne ne doit croire voir l'événement.
- La photo occupe le haut de l'écran, avec un mouvement lent autour du sujet ; le pays et la légende sont toujours sur fond noir, jamais dans la photo.
- Jamais de point à la fin. Pour finir : « Rien n'est écrit à l'avance / La suite, c'est à vous de l'écrire », Scénario, l'adresse du site.
- Moins d'une minute. Quatre musiques classiques du domaine public (Musopen), une par semaine à tour de rôle.
- Fabriqué le samedi après-midi par `reel-meteo.yml` (entrée « film »), il paraît le dimanche à 15 h sur Instagram, Facebook et Threads, sans validation à la main. Ses contrôles sont écrits en tête du programme ; à moins de cinq sujets sûrs, il n'y a pas de film et l'alerte paraît sur le tableau de bord.
