# Relecture de l'édition de demain

Décision du propriétaire, 28 décembre 2026 : les modèles d'OpenRouter écrivent, Claude vérifie, sur son forfait. Exemple à l'origine de la règle :
« trente-deux bombes », chiffre absent de toutes les sources, était devenu la phrase à retenir de l'édition du 29 décembre.

## 1. Comment cela tourne

- `.github/workflows/relecture-edition.yml`, sur GitHub (choix du propriétaire), dès que « Générer preview édition » a réussi. Lancement à la main : `essai` = vrai montre les corrections sans rien modifier.
- Secret `CLAUDE_CODE_OAUTH_TOKEN` : jeton du forfait (`claude setup-token`, valable un an, à refaire avant le 28 décembre 2027). Jamais de clé API : elle se paie en plus.
- `scripts/edition/relecture_claude.py` lit la part restante du forfait par un tout petit appel, puis `relecture_edition.peut_relire` décide. Jeton refusé ou expiré, panne, ou pas assez de forfait :
  la même relecture passe par OpenRouter, `google/gemini-3.7-flash`, sans recherche web (choix du propriétaire). Sans recherche web, ce secours
  ne corrige que ce qu'une source contredit et signale le reste : au premier essai, il voulait retirer trois faits vrais. S'il doit refaire le jeton, l'issue du jour le dit.
- Le dépôt est public : la part restante du forfait n'est jamais écrite dans le journal, seulement ce qu'une relecture a pris.

## 2. Sécurité

Claude reçoit le texte et les articles, et rend une liste de corrections. Il n'a que la recherche web : ni fichier, ni commande. Un texte de presse piégé ne peut donc rien faire d'autre
que proposer une phrase. `appliquer()` limite les corrections (extrait exact, longueur, ni lien ni balise) et protège la question, la réponse et les pourcentages.

## 3. Chercher

- **Sujet dépassé** : l'événement a déjà eu lieu, ou une nouvelle change la réponse. C'est le plus grave.
- **Chiffre, date, nom, citation** : chacun se trouve dans une source. Sinon, le retirer ou le remplacer par un fait prouvé.
- **Exagération** : « unanime », « tous », « historique », une intention prêtée à quelqu'un.
- **Attribution** : ce que seule une partie affirme lui est attribué.
- **Cohérence** : la réponse, les pourcentages et les trois scénarios disent la même chose ; la phrase à retenir et les chiffres clés sont prouvés et se lisent seuls.
- **Règle des titres** : `REGLE_TITRES` (`scripts/edition/pedagogie.py`). Photo : elle évoque le sujet.

Rien à corriger : ne rien modifier. Ne pas réécrire une phrase juste pour le plaisir.

## 4. Après

- Corrections : l'aperçu est refait sans appel payant (`appliquer_photo_preview.py`), enregistré, et une issue « Relecture de l'édition du … » dit ce qui a changé.
- Sujet dépassé ou point à regarder : signalé dans la même issue, rien n'est décidé à la place du propriétaire. Panne : `alerte-echec.yml` prévient, l'édition paraît quand même.
