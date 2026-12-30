# Le style de Scénario

Décision du propriétaire, 30 décembre 2026 : « C'est notre stratégie d'avoir un vrai style. » Toute image et toute vidéo qui part sur les
réseaux se reconnaît au premier regard. C'est le style du site : celui d'un journal.

Un seul fichier le contient : `scripts/social/charte.py`. On n'écrit jamais une couleur, une police ou un bandeau ailleurs. Pour changer le
style, on change ce fichier, et tout suit.

## Les huit règles

1. **Fond blanc**, comme le site. Ni crème, ni fond noir, ni dégradé, ni voile sombre sur la photo.
2. **Le bandeau en tête**, comme la une d'un journal : « Scénario » au centre, la rubrique ou la date à gauche, lesscenarios.fr à droite.
   Il est au-dessus de la photo, jamais dessus : rien ne cache l'image.
3. **Une grande photo, bord à bord.** Elle prend toute la place que le texte laisse, donc jamais de vide. Un visage reste entier.
4. **Le filet noir** sous la photo. Dans un carrousel ou une vidéo, il se remplit d'ocre à mesure qu'on avance.
5. **L'étiquette ocre** : « Monde · Politique », « Le contexte », « Notre réponse ». Pour une nouvelle, le temps suit, au trait : « Inquiétant ».
6. **Le titre en Archivo, gras et resserré**, noir, très grand. C'est lui qu'on lit d'abord.
7. **Une ou deux phrases entières** dessous, qui ajoutent un fait. Jamais coupées.
8. **Le pied** : la source à gauche, et à droite la flèche ronde ocre s'il y a une carte après.

Jamais de texte écrit sur une photo, de cadre, d'émoji, ni de crédit photo sur l'image (il est à la fin du texte de la publication).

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

Il s'ouvre sur un téléphone qui montre la nouvelle la plus forte du jour. Un doigt la touche, elle s'agrandit, puis les autres suivent.
Plus de ciel d'orage en ouverture : le 25 décembre, 82 % des gens partaient dès les premières secondes.
