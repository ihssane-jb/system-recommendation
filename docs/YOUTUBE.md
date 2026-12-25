# Cours et vidéos YouTube

## Configurer la clé

1. Dans [Google Cloud Console](https://console.cloud.google.com/), créer ou choisir un projet.
2. Activer **YouTube Data API v3** (API et services → Bibliothèque).
3. Créer une **clé API** (API et services → Identifiants), puis la restreindre à YouTube Data API v3. Une restriction par site web (référent HTTP) ne convient pas : les appels viennent du serveur.
4. Renseigner `YOUTUBE_API_KEY=` dans `.env` (jamais dans le dépôt), puis lancer `docker compose up -d`.

La clé reste côté serveur. Elle est transmise à YouTube en en-tête et n’est jamais envoyée au navigateur. Sans clé, le reste de la plateforme fonctionne, y compris la lecture des vidéos déjà ajoutées.

## Ajouter un cours

Administration → **Contenus et comptes** → **Ajouter des vidéos YouTube** :

- coller le lien d’une **playlist** : elle devient un cours ordonné (200 vidéos maximum) ;
- coller le lien d’une **vidéo** ;
- ou saisir des mots pour **rechercher** (12 résultats).

Choisir les vidéos, un cours existant ou nouveau, le thème et le niveau. Titre, description, durée et mots-clés viennent de YouTube, et restent modifiables ensuite avec l’ordre dans le cours. Une vidéo ne peut figurer qu’une fois par cours. Les vidéos privées, en direct, ou dont l’auteur interdit la lecture intégrée sont refusées avec leur motif.

L’import de fichiers MP4/PDF n’est plus proposé dans l’interface. Les fichiers déjà importés restent lisibles.

## Quota

Une recherche consomme beaucoup plus de quota que l’analyse d’un lien : préférer les liens directs. Le quota de votre projet est visible dans Google Cloud Console.

## Suivi de lecture

La lecture utilise l’API IFrame officielle (sans clé). Lecture, pause, attente, vitesse et fin sont signalées par le lecteur. Les **déplacements** ne le sont pas : ils sont déduits en comparant toutes les 500 ms la position au temps écoulé. Un déplacement de moins d’environ 1,5 seconde peut passer inaperçu, tout comme un saut effectué pendant que le navigateur ralentit l’onglet masqué. Les intervalles lus sont transmis par tranches d’environ 10 secondes. Une vidéo regardée directement sur YouTube n’est pas suivie.
