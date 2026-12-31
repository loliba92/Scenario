#!/usr/bin/env bash
# Après un push refusé : replace le dernier commit au-dessus de main, sans rien refaire, si l'autre enregistrement n'a touché aucun de nos fichiers.
# Seul dashboard.html peut être commun : on garde alors la version de main (nos cartes y reviennent au passage suivant).
# Code 1 : un autre fichier est commun, il faut repartir de zéro. Jamais de fusion de textes à l'intérieur d'un même fichier.
main() {
  for _ in 1 2 3; do
    git fetch -q origin main || return 1
    avant=$(git merge-base HEAD origin/main)
    communs=$(comm -12 <(git diff --name-only "$avant" origin/main | sort) <(git diff --name-only "$avant" HEAD | sort))
    if [ "$communs" = "dashboard.html" ]; then
      git checkout -q origin/main -- dashboard.html && git commit -q --amend --no-edit || return 1
    elif [ -n "$communs" ]; then
      echo "Fichiers modifiés des deux côtés : $communs"
      return 1
    fi
    git rebase -q origin/main || { git rebase --abort; return 1; }
    git push -q origin HEAD:main && { echo "Enregistré après l'autre mise à jour, sans rien refaire."; return 0; }
  done
  return 1
}
main; exit
