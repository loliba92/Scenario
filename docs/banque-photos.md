# Banque de photos libres

- Sujets, mots qui les désignent, photos, auteurs, licences : `data/banque-photos.json`. Fichiers : `assets/banque/`.
- Quand le titre d'une actualité nomme un sujet, sa photo passe avant celle du média (images d'actualité, carrousel et Reel météo). Sinon, photo du média. Jamais pour un décès.
- Rotation : la photo montrée le moins récemment passe d'abord (`data/banque-usage.json`), jamais deux fois la même dans un carrousel.
- Crédits : jamais sur les images, une ligne « Photos : » en fin de texte. Pour les licences CC BY et CC BY-SA, cette mention est obligatoire.

## Règles pour ajouter une photo
1. Licence libre lue sur Wikimedia Commons (domaine public, CC0, CC BY, CC BY-SA).
2. Aucune image générée par une IA.
3. La personne est seule : une photo avec quelqu'un d'autre ferait croire à un autre événement.
4. 700 px de large au moins, récente, de préférence sur le vif (discours, réunion, déplacement).
5. Plus un sujet revient dans l'actualité, plus il a de photos.

## La routine quotidienne
`banque-photos.yml` passe chaque jour (10 h 41 l'hiver), gratuitement, avec `scripts/edition/enrichir_banque.py` :
- les personnalités les plus citées de la semaine d'abord, 2 photos au moins, une de plus toutes les 5 citations, 8 au plus ;
- 8 photos ajoutées par jour au plus, prises dans les articles de Wikipédia sur la personne ;
- contrôle automatique : licence, nom de la personne seule dans le nom du fichier, un seul visage visible, moins de quatre ans, 700 px, pas de scène déjà présente ;
- une photo repérée à l'œil s'inscrit dans « a_prendre » (fiche du sujet) : la routine la prend en premier ;
- une personne nouvelle, très citée, entre dans la banque si Wikidata confirme qu'elle est vivante.

Les lieux et les contextes (Ukraine, sommets, El Niño…) s'ajoutent à la main : aucun contrôle automatique ne garantit qu'une photo de ce genre dit vrai.

Retirer une photo : effacer sa ligne dans `data/banque-photos.json` et son fichier, puis inscrire le nom Commons du fichier dans `data/banque-refus.json`.
Essai sans rien ajouter : lancer le passage à la main avec « essai », les photos trouvées sont en pièce jointe.
