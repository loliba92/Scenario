# Incident du 13 décembre 2026 — fichiers vides en ligne

**Constat** : après le déploiement de 19 h 01 (UTC), l'hébergement a servi des fichiers vides (taille 0 octet, code 200) pour environ deux fichiers sur trois : accueil, page Actualité, `podcast.xml`, nombreuses images. Le dépôt était intact (`index.html` : 150 375 octets sur `main`).

**Vérification rapide** : `curl -s -o /dev/null -w "%{size_download}\n" https://lesscenarios.fr/index.html` doit afficher une taille non nulle ; idem pour `podcast.xml`.

**Remède** : un nouveau déploiement (nouveau commit sur `main`). Ce fichier a servi à en déclencher un.

## Nettoyage du 13 décembre 2026

Les 114 images de `assets/social/pub/` (≈ 120 Mo) ont été retirées : la publication « Le saviez-vous » est désactivée (voir `docs/CRON-JOB-SETUP.md`) et aucune page du site ne les utilise. Le script `scripts/pub/` et `scripts/social/generate_pub_image.py` restent, pour pouvoir relancer la fonction et régénérer les images.
