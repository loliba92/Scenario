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

## La signature de toutes nos vidéos (2 janvier 2027)

Sa demande : « toujours la même musique au démarrage, ça créera une certaine signature ». Chaque vidéo s'ouvre de la même façon, pendant 2,7 secondes : fond noir tout simple, « Scénario » sur le choc grave, « présente » sur la note de piano ; puis l'image et la musique du jour sortent ensemble du noir, en fondu.
- Une seule place dans le code : `film.encoder` (`SIGNATURE`), par où passe toute vidéo. Ne jamais l'écrire ailleurs, ni ajouter un décor derrière.
- Le jingle (`assets/social/films/jingle.mp3`) a été composé pour Scénario et choisi par lui parmi cinq (le n° 4). Celui d'iMovie auquel il pensait a été écarté : sa licence semble réservée à un usage personnel.

## Le Reel du soir

Même style que le film du dimanche (demande du propriétaire, 1er janvier 2027 : l'ancien, avec ses battements et ses sauts, était « un peu trop agressif »). `generate_meteo_reel.py` prend les premières nouvelles de la une (`scripts/edition/une.py`), et contient les textes et l'ordre ; montage, son et ombres viennent de `film.py`.
- Ouverture : la signature, puis la photo de la nouvelle la plus forte sort du noir entre deux bandes, et son titre paraît vers trois secondes, à sa place définitive ; les bandes s'ouvrent derrière lui sur l'élan de la musique. Quatre personnes sur cinq partaient avant le premier titre : il ne doit jamais arriver plus tard. Rien ne se déplace dans l'image, sauf les bandes.
- Un visage trop grand pour la fente n'y est jamais coupé : la photo reste alors entière, le titre se lit dedans, sans bandes.
- Une seule lumière pour des photos venues de partout (`etalonner`), des bords un peu plus sombres ; pas de grain, qui scintille une fois compressé.
- Deux contrôles avant le montage (accord du propriétaire, 1er janvier 2027) : chaque photo, la nôtre ou celle d'un journal, est regardée dans le cadre de la vidéo (`photo_juste` : ni grand mot étranger au sujet, comme « Davos », ni décor quelconque) ; chaque texte est relu pour l'heure de parution (`a_l_heure` : ce qui est passé n'est plus « attendu »). Une nouvelle sans bonne photo, ou dépassée, laisse sa place à la suivante de la une.
- Une musique différente chaque soir (demande du propriétaire, 2 janvier 2027 ; d'abord toujours « Time and Space ») : la liste `musiques_reel` de `decor.json`, mélangée une fois, passe en entier avant qu'une musique revienne (`musique_du`). Du cinéma, de l'élan, jamais mortifère ; il les écoute avant qu'elles entrent. Licence CC BY 4.0 : l'auteur est cité dans le texte de la publication, sans quoi nous n'avons pas le droit de l'utiliser. Pour en ajouter une : un extrait de 38 secondes environ, calme puis un élan à 3,1 secondes (`ouverture`, les bandes noires s'ouvrent), et quatre temps forts espacés de 7 à 7,7 secondes (`coupes`).
- Quatre nouvelles d'environ sept secondes : le titre en blanc dans la photo, l'explication dessous sur fond noir. Ni battement, ni saut, ni pictogramme, jamais deux textes mêlés.
- **Les effets de cinéma** (son accord, 2 janvier 2027 : « il ne faut pas que ça fasse un clip de photos, il faut un vrai film ») :
  - la profondeur (`film.Camera`, aussi dans le film du dimanche) : le premier plan et le décor ne bougent pas à la même vitesse, comme si une caméra se déplaçait ; un mouvement différent à chaque photo. Un petit modèle libre lit ce qui est proche et ce qui est loin ; il tourne chez nous, gratuitement, et ne crée aucune image. S'il manque, la photo avance simplement, et la vidéo part quand même ;
  - le noir et blanc, une seule fois : la première photo prend ses couleurs quand la musique s'élance et que les bandes s'ouvrent. Nulle part ailleurs, car chez nous il annonce un décès ; la photo d'un décès, elle, reste en noir et blanc ;
  - entre deux nouvelles, sur un temps fort : les bandes noires se ferment et se rouvrent, ou, une seule fois, une mise au point du flou au net.
- Pour finir, des lanternes dans la nuit : « Le monde aujourd'hui », le mot du jour, sa note sur 10, « Scénario » ; les bandes se referment avec la musique. Quarante et une secondes en tout.

## Le film du dimanche : « La semaine en six verbes »

Chaque belle nouvelle de Monde & Culture devient un verbe (Réparer, Croire, Transmettre…), écrit en très grand : d'abord sur un geste filmé en plein écran, puis dans la vraie photo de la nouvelle, avec le pays ; une légende d'une phrase dessous. `scripts/social/film.py`, décors et musiques dans `assets/social/films/decor.json`.
- Ouverture de grand film (demande du propriétaire, 1er janvier 2027) : la signature, puis un plan dans une fente large de cinéma et deux gestes brefs ; le titre en grand ; puis les bandes noires s'ouvrent jusqu'au plein écran sur l'élan de la musique (`ouverture` dans `decor.json`). Ni rayures, ni flashs, ni faux vieux film.
- La même idée sert tout le film : le bas de l'image monte ou descend entre le geste et la photo, coupe franche sur la note, jamais deux images mêlées. À la fin, le slogan arrive en trois temps et les bandes se referment. `y` dans `decor.json` : la hauteur du sujet de chaque plan, pour ne jamais couper une tête dans la fente.
- Par verbe : le geste pendant une seconde et demie, puis la nouvelle pendant cinq secondes et demie ; chaque changement tombe sur une note.
- La légende apprend un détail précis (un âge, une date, un nombre, un objet), jamais une généralité : 105 caractères au plus, écrite d'après le texte des articles et non d'après leurs extraits (remarque du propriétaire, 1er janvier 2027).
- Les gestes sont une réserve choisie à la main (`gestes` dans `decor.json`), chacun avec ses verbes ; Claude ne peut prendre que ces verbes. Pour en ajouter un : une vidéo verticale libre de Pexels, regardée au moment exact où elle sera montrée. Jamais de lieu ni de légende dessus : personne ne doit croire voir l'événement.
- La photo occupe les deux tiers de l'écran, avec un mouvement lent autour du sujet ; le pays et le verbe sont écrits en blanc dans le bas de la photo, sur une ombre progressive (son idée, 1er janvier 2027), la légende dessous, sur fond noir.
- Jamais de point à la fin. Pour finir : « Rien n'est écrit à l'avance / La suite, c'est à vous de l'écrire », Scénario, l'adresse du site.
- Une minute environ. Une seule musique, toujours la même : « La Moldau », de Smetana (choix du propriétaire, 1er janvier 2027). Pour en ajouter une : un passage calme de sept secondes puis un élan (`ouverture`), et treize notes nettes où tombent les changements d'image (`coupes`).
- Fabriqué le samedi après-midi par `reel-meteo.yml` (entrée « film »), il paraît le dimanche à 15 h sur Instagram, Facebook et Threads, sans validation à la main. Ses contrôles sont écrits en tête du programme ; chaque photo est regardée au début et à la fin de son mouvement (un reste du logo de la BBC était passé le 1er janvier 2027) ; à moins de cinq sujets sûrs, il n'y a pas de film et l'alerte paraît sur le tableau de bord.
