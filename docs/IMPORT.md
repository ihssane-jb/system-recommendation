# Importer des interactions JSON

Administration → **Interactions** → **Importer des interactions**. Le fichier est d’abord vérifié sans rien enregistrer ; confirmer ensuite avec **Importer ces interactions**. Les données apparaissent dans le même tableau de bord que la collecte en direct, marquées « importé », et alimentent les recommandations.

Exemple prêt à l’emploi : [exemples/interactions.json](exemples/interactions.json).

## Format

Une liste, ou un objet contenant `interactions` ou `events`. Maximum 50 000 éléments et 40 Mo.

```json
{
  "interactions": [
    { "user": "alice@exemple.fr", "youtube_id": "aqz-KE-bpKQ", "event_type": "view",
      "occurred_at": "2026-12-01T09:00:00Z", "from_seconds": 0, "to_seconds": 300 },
    { "user": "alice@exemple.fr", "youtube_id": "aqz-KE-bpKQ", "event_type": "useful",
      "occurred_at": "2026-12-01T09:06:00Z", "value": true }
  ]
}
```

| Champ | Obligatoire | Contenu |
|---|---|---|
| `user` (ou `email`, `participant`, `user_id`) | oui | E-mail, identifiant ou pseudonyme de l’apprenant |
| `resource_id` (ou `youtube_id`, `url`, `resource`) | oui | Ressource existante. Une vidéo présente dans plusieurs cours exige `resource_id` |
| `event_type` (ou `type`) | oui | Voir ci-dessous |
| `occurred_at` (ou `timestamp`, `date`) | oui | Date ISO 8601 ; UTC si aucun fuseau n’est indiqué |
| `position_seconds`, `payload` | non | Comme dans [EVENTS.md](EVENTS.md) ; `from_seconds`/`to_seconds` acceptés aussi à la racine |
| `event_id`, `session_id`, `sequence` | non | Sans `session_id` : une session par apprenant, ressource et jour |

Types simplifiés :

- `view` : portion regardée, de `from_seconds` à `to_seconds` (par défaut, la vidéo entière) ;
- `favorite` et `useful` : avis, avec `value` à `true` ou `false`. Le plus récent l’emporte, y compris face à un avis donné sur la plateforme.

Types détaillés : `play`, `playing`, `pause`, `seek`, `rate_change`, `heartbeat`, `waiting`, `visibility_change`, `ended`, `resource_download`.

## Règles

- **Doublons** : réimporter le même fichier n’ajoute rien. La déduplication utilise `event_id`, sinon le contenu.
- **Erreurs** : un élément invalide est rejeté avec son numéro et son motif ; les autres sont importés.
- **Apprenants inconnus** : créés par défaut (option désactivable), avec un mot de passe aléatoire non communiqué : ces comptes ne permettent pas de se connecter. Sans e-mail, une adresse `import-…@import.invalid` est générée.
- **Ressources inconnues** : rejetées. Ajouter d’abord les vidéos au catalogue.
- **Exports** : un fichier issu d’« Exporter JSON » est accepté ici ou sur une autre installation ayant les mêmes `resource_id`.
- **Période et rétention** : elles portent sur la date de réception, donc la date d’import. L’historique d’un participant affiche la date réelle.

API : `POST /admin/imports/interactions?dry_run=true&create_users=true`, réservée aux administrateurs.
