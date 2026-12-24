# Cron-Job.org Setup — Scheduling centralisé

Tous les workflows automatiques du site passent par cron-job.org (décision
utilisateur, 21 septembre 2026) au lieu des crons GitHub natifs — plus
fiable, un seul endroit pour tout voir/modifier.

## 1. Créer un token GitHub (Personal Access Token)

1. Va sur https://github.com/settings/tokens
2. **Generate new token** → **Tokens (classic)**
3. Nom : `scenario-cron-trigger`
4. Permissions :
   - ✅ `repo` (full control of private repositories)
   - ✅ `workflow` (update GitHub Action workflows)
5. Génère et **copie le token** (ne le perds pas !)

## 2. Les jobs sur cron-job.org (relevé du 12 novembre 2026)

Chaque job = même structure (`POST` vers `dispatches`), seuls le workflow et
l'heure changent. Les horaires ci-dessous sont ceux configurés sur cron-job.org.

```
URL to call:          https://api.github.com/repos/loliba92/Scenario/actions/workflows/NOM.yml/dispatches
Request method:       POST
Custom HTTP headers:
  Authorization:       token YOUR_GITHUB_TOKEN
  Accept:               application/vnd.github+json
Request body (JSON):  {"ref": "main"}
```

| Job cron-job.org | Workflow (`.github/workflows/`) | Heure UTC | Fréquence | Rôle |
|---|---|---|---|---|
| Generation du Preview | `daily-preview.yml` | **13:15** | chaque jour | Génère le brief et `preview.html` pour DEMAIN |
| Redaction et publication | `post-edition.yml` | **06:00** | chaque jour | Publie l'édition du jour (index, archives, flux) |
| ~~Pub~~ | `pub.yml` | ~~08:00~~ | désactivé le 13 décembre 2026 | Post « Le saviez-vous » retiré : plus de déclencheur automatique, travail cron-job.org à supprimer |
| Dashboard / Mise a jour audience | `audience.yml` | **08:00** et **12:00** | chaque jour | Tableau de bord, données d'audience |
| Mise a jour audience (reads) | `reads.yml` | **11:00** et **12:00** | chaque jour | Lectures par édition |
| Mise a Jour SEO Google Search Console | `gsc.yml` | **05:05** | chaque jour | Données Search Console |
| Signaux | `signaux.yml` | **16:00** | chaque jour | Point quotidien des échéances, résultats vérifiés, page « À venir » |
| Generation du Scenario de la semaine | `hebdo.yml` | **12:00** | dimanche | Récap hebdomadaire |
| Recherche des Sujets Priroitaires | `hot-topics.yml` | **05:00** (heure de Paris ; 04:00 UTC en hiver) | chaque jour | Passage **complet** : file de sujets, échéances fermes, carte « Derniers sujets » et page « L'actualité » |
| Actualité — rafraîchissement (3 jobs) | `hot-topics.yml` avec `{"ref": "main", "inputs": {"mode": "page"}}` | **07:00**, **13:00** et **18:00** (heure de Paris ; le passage du matin est passé de 08:00 à 07:00 le 14 décembre 2026, pour que les actualités soient à jour avant 07:30) | chaque jour | Passage **page seulement** : relit les flux et met à jour la page « L'actualité », l'accueil et le flux RSS, sans toucher à la file de sujets ni créer d'issue |

**Actualité du jour (décision du 12 décembre 2026) :** `hot-topics.yml` tourne désormais
quatre fois par jour. Le passage de 05:00 est le passage complet, déjà en place : il alimente
la file de sujets avant la rédaction de l'édition de 06:00. Les trois autres (07:00, 13:00, 18:00)
sont trois jobs cron-job.org supplémentaires, réglés comme les autres (même URL, même en-tête),
avec ce corps de requête, qui sélectionne le mode « page seulement » :

```
{"ref": "main", "inputs": {"mode": "page"}}
```

**Créneau facultatif de l'après-midi (24 décembre 2026) :** un job de plus entre 15 h et 16 h 59 (15:00 conseillé), même corps, ajoute deux
actualités. Quotas par fenêtre (heure de Paris) : 7 h-10 h 59 trois, 12 h-14 h 59 trois, 15 h-16 h 59 deux, 17 h-20 h 59 trois. Un second
passage dans la même fenêtre n'ajoute que ce qui manque. Le corps `{"ref": "main", "inputs": {"mode": "buffer"}}` envoie seulement ce qui
attend déjà dans le flux, sans appel à un modèle.

Le mode par défaut (corps `{"ref": "main"}`) reste le passage complet. Les exécutions sont mises
en file (`concurrency`) : jamais deux en parallèle. Le tableau de bord privé affiche la ligne « Page
actualité » (sans incident, étapes ignorées, ou aucun bilan récent).

`signaux.yml` tourne à 16h00 UTC, et non à 05h30 comme indiqué auparavant.

Les workflows `enrich-sujets.yml` (chaque soir à 18h23 UTC) et `valider-sujets.yml`
(manuel) sont déclenchés par GitHub ou à la main, sans job cron-job.org.

La version anglaise du site a été retirée en décembre 2026 : il n'y a plus de traduction à déclencher.

## 3. Configurer chaque job sur cron-job.org

Pour chacun des 4 jobs ci-dessus :

1. https://cron-job.org → **Create** un nouveau job
2. Title : nom du job (ex. "Scénario — Publication prod")
3. URL, méthode, headers, body : voir tableau ci-dessus (adapter
   `event_type`)
4. **Execution schedule** :
   - Preview / Prod / Pub : `Daily`, heure UTC du tableau, Timezone `UTC`
   - Hebdo : `Weekly`, jour = `Sunday`, heure `11:00 UTC`
5. **Save**

## 4. Test manuel (avant d'activer le cron)

```bash
# Remplace EVENT_TYPE par trigger-preview / trigger-post-edition / trigger-pub / trigger-hebdo
curl -X POST \
  https://api.github.com/repos/loliba92/Scenario/dispatches \
  -H "Authorization: token YOUR_GITHUB_TOKEN" \
  -H "Accept: application/vnd.github.v3+json" \
  -d '{"event_type":"EVENT_TYPE"}'
```

Si succès → le workflow correspondant se lance sur GitHub (onglet Actions).

## Architecture

```
Cron-Job.org (4 jobs, horaires différents)
    ↓
POST https://api.github.com/repos/loliba92/Scenario/dispatches
    ↓
GitHub reçoit un repository_dispatch event (event_type distinct par job)
    ↓
┌─────────────────┬──────────────────────┬───────────────┬────────────────┐
│ trigger-preview  │ trigger-post-edition │ trigger-pub   │ trigger-hebdo  │
│  daily-preview   │    post-edition      │    pub.yml    │   hebdo.yml    │
│      .yml        │        .yml          │               │                │
└─────────────────┴──────────────────────┴───────────────┴────────────────┘
```

## Logs & Monitoring

- Workflow logs : https://github.com/loliba92/Scenario/actions
- Cron-Job logs : https://cron-job.org/en/jobs (dashboard)

## Troubleshooting

**Workflow ne se déclenche pas :**
1. Vérifie le token GitHub (pas expiré ?)
2. Vérifie la config cron-job.org (event_type exact, URL correcte)
3. Teste avec `curl` (voir ci-dessus)
4. Check GitHub Actions logs

**Erreur "Unauthorized" :**
- Token expiré ? Crée-en un nouveau
- Permissions insuffisantes ? Ajoute le scope `workflow`

**Le site n'est pas publié malgré un run vert de post-edition.yml :**
- Vérifie que `publish` n'a pas été mis à `false` (input manuel uniquement
  — le trigger cron-job.org utilise toujours le défaut `true`)
