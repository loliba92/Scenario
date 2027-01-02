# Banque de photos libres

- Sujets, mots qui les désignent, photos, auteurs, licences : `data/banque-photos.json`. Fichiers : `assets/banque/`.
- Quand le titre d'une actualité nomme un sujet, sa photo passe avant celle du média (images d'actualité, carrousel et Reel météo). Sinon, photo du média. Jamais pour un décès.
- Rotation : la photo montrée le moins récemment passe d'abord (`data/banque-usage.json`), jamais deux fois la même dans un carrousel.
- Crédits : jamais sur les images, une ligne « Photos : » en fin de texte. Pour les licences CC BY et CC BY-SA, cette mention est obligatoire.

## Règles pour ajouter une photo
1. Licence libre lue sur Wikimedia Commons (domaine public, CC0, CC BY, CC BY-SA), ou licence Pexels.
2. Aucune image générée par une IA.
3. La personne est seule : une photo avec quelqu'un d'autre ferait croire à un autre événement.
4. 700 px de large au moins, récente, de préférence sur le vif (discours, réunion, déplacement).
5. Plus un sujet revient dans l'actualité, plus il a de photos.

## La routine quotidienne
`banque-photos.yml` passe chaque jour (10 h 41 l'hiver), gratuitement, avec `scripts/edition/enrichir_banque.py` :
- les personnalités les plus citées de la semaine d'abord, 2 photos au moins, une de plus toutes les 5 citations, 8 au plus ;
- une personne citée trois fois dans la semaine a aussi droit à quatre photos en largeur, où la tête tient entière : le site n’emploie que celles-là ;
- 8 photos ajoutées par jour au plus, prises dans les articles de Wikipédia sur la personne, puis dans sa catégorie sur Wikimedia Commons ;
- contrôle automatique : licence, nom de la personne seule dans le nom du fichier, un seul visage visible, moins de quatre ans, 700 px, pas de scène déjà présente, et aucun texte, slogan ou logo lisible (un regard de Gemini, moins de 2 centimes par jour) ;
- une photo repérée à l'œil s'inscrit dans « a_prendre » (fiche du sujet) : la routine la prend en premier ;
- une personne nouvelle, très citée, entre dans la banque si Wikipédia confirme qu'elle est vivante (trois citations dans la semaine) ;
- rien de trouvé pour une personne : elle attend une semaine et les suivantes ont leur tour (`data/banque-recherches.json`) ; un site occupé n'arrête plus la journée ;
- plus de trois jours sans photo nouvelle : le contrôle du soir le signale.

## Les thèmes (Ukraine, IA, pétrole…)
`data/banque-themes.json` : les mots qui désignent le thème et ce qu'il faut chercher. Depuis le 2 janvier 2027 (demande du propriétaire), la routine
du matin part de ce qui manque :
1. DeepSeek lit les titres importants de la semaine pour lesquels nous n'avons rien et propose trois thèmes nouveaux au plus (marqués « auto ») ;
2. les thèmes cités et encore vides sont cherchés d'abord, trois par jour, douze regards de Gemini au plus (environ trois centimes par jour) ;
3. chaque thème du jour a la même part des regards (quatre) ; un thème sans bonne photo laisse deux jours aux autres, puis les photos suivantes sont regardées.
Le champ « themes » du passage force un thème précis. Règles :
- seulement des images jugées « de qualité » par Wikimedia Commons, 1 200 px au moins ;
- Gemini donne son avis sur chacune : reconnaissable, juste quelle que soit la nouvelle, sans événement précis ni personne au premier plan ;
- un thème ne sert qu'avec trois photos au moins, après les personnes et les lieux ;
- jamais pour un événement précis (séisme, explosion, découverte…) : la photo du média reste.
- des scènes habitées plutôt que des monuments : rue, geste, foule, métier (choix du propriétaire, 24 décembre 2026) ;
- photos Pexels choisies à l'œil : lieu confirmé par la légende (la recherche mélange les villes), **aucun visage reconnaissable** (de dos, de loin, mains, silhouettes ; demande du propriétaire, 24 décembre 2026), pas de mise en scène
  ni d'ambiance gaie pour un pays en guerre. Pexels n'est appelé par aucune tâche automatique.

Ajouter un thème : une ligne dans ce fichier suffit.

Retirer une photo : effacer sa ligne dans `data/banque-photos.json` et son fichier, puis inscrire le nom Commons du fichier dans `data/banque-refus.json`.
Essai sans rien ajouter, gratuit : lancer le passage à la main avec « essai » ; les photos trouvées sont en pièce jointe, à trier à l'œil.
