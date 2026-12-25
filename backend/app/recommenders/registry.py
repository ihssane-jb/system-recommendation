from pathlib import Path

from .embeddings import Embeddings
from .embeddings_mmr import EmbeddingsMMR
from .hybrid_content_mmr import HybridContentMMR
from .hybrid_weighted import HybridWeighted
from .item_knn import ItemKNN
from .legacy import LegacyContent
from .popular import Popular
from .rules import PedagogicalRules
from .svd import SVD
from .tfidf import Tfidf
from .tfidf_mmr import TfidfMMR
from .user_knn import UserKNN
from .semantic import encoder

FAMILIES = [
    {'id': 'content', 'name': 'Basés sur le contenu', 'description': 'Comparer les intérêts aux métadonnées des ressources.'},
    {'id': 'collaborative', 'name': 'Collaboratifs', 'description': 'Apprendre des interactions entre utilisateurs et ressources.'},
    {'id': 'filtering', 'name': 'Filtres et règles', 'description': 'Sélectionner selon des contraintes pédagogiques.'},
    {'id': 'hybrid', 'name': 'Hybrides', 'description': 'Combiner contenu, collaboratif et règles.'},
    {'id': 'baselines', 'name': 'Références', 'description': 'Méthodes simples conservées pour comparaison.'},
]

MMR = {'lambda': {'default': .7, 'min': 0, 'max': 1, 'label': 'λ MMR', 'help': '1 privilégie la pertinence ; une valeur plus faible pénalise davantage la redondance.'}, 'candidate_pool': {'default': 50, 'min': 1, 'max': 200, 'label': 'Candidats MMR', 'help': 'MMR sélectionne dans les meilleurs candidats ; ce nombre doit être au moins égal à K.'}}

NEIGHBOURS = {'default': 20, 'min': 1, 'max': 200, 'integer': True, 'label': 'Voisins', 'help': 'Nombre maximal de voisins les plus proches pris en compte.'}
SHRINKAGE = {'default': 1, 'min': 0, 'max': 100, 'label': 'Amortissement', 'help': 'Réduit les similarités fondées sur peu d’observations communes. 0 = aucun.'}
COLLABORATIVE_LIMITS = ['Apprenant sans historique, ou seul sur la plateforme : repli explicite sur la popularité.', 'Une ressource jamais consultée ne peut pas être recommandée.', 'Les ressources déjà consultées sont exclues : la liste peut contenir moins de K résultats.']


def weight(default, label, help_):
    return {'default': default, 'min': 0, 'max': 1, 'label': label, 'help': help_}


def entry(id_, name, algorithm, summary, steps, formula, limitations, parameters=None, semantic=False, family='content', interactions=False, inputs='Profil : intérêts déclarés. Ressources : titre, thème, mots-clés et description. Le contenu des vidéos et des PDF n’est pas analysé.', companions=()):
    return {'id': id_, 'name': name, 'algorithm': algorithm, 'summary': summary, 'steps': steps, 'formula': formula, 'limitations': limitations, 'parameters': parameters or {}, 'semantic': semantic, 'family': family, 'interactions': interactions, 'inputs': inputs, 'companions': companions, 'version': '1.0.0'}


ENGAGEMENT = 'Interactions de tous les apprenants : couverture vidéo, revisionnage, favoris et avis. Les intérêts saisis ne sont pas utilisés.'

ENTRIES = [
    entry('tfidf', 'TF-IDF + cosinus', Tfidf(), 'Une référence lexicale pondérant les mots distinctifs du catalogue.', ['Construire un texte par ressource : titre (deux fois), thème, mots-clés, description.', 'Apprendre TF-IDF sur le catalogue actif : mots et bigrammes, normalisation L2.', 'Transformer les intérêts déclarés avec le même vocabulaire.', 'Trier par similarité cosinus, puis identifiant en cas d’égalité.'], 'score(u, i) = cosinus(TF-IDF(intérêts), TF-IDF(ressource))', ['Les synonymes sans mot commun restent difficiles.', 'Profil vide ou vocabulaire sans recouvrement : repli explicite sur la popularité.']),
    entry('tfidf_mmr', 'TF-IDF + MMR', TfidfMMR(), 'Diversifier les meilleurs résultats lexicaux.', ['Calculer les scores TF-IDF.', 'Retenir les meilleurs candidats.', 'Choisir progressivement le contenu qui combine pertinence et faible similarité avec les contenus déjà sélectionnés.'], 'MMR(i) = λ × pertinence(i) − (1 − λ) × max(similarité(i, sélection))', ['MMR est un réordonnancement, pas un encodeur.', 'Une diversité plus forte peut diminuer la pertinence.', 'λ = 1 reproduit le classement de pertinence.'], MMR),
    entry('embeddings', 'Sentence Transformers + cosinus', Embeddings(), 'Retrouver des ressources sémantiquement proches, même sans mots identiques.', ['Préparer le modèle multilingue sur le serveur.', 'Encoder et mettre en cache les textes des ressources.', 'Encoder localement les intérêts de l’utilisateur.', 'Classer par cosinus positif entre vecteurs normalisés.'], 'score(u, i) = max(0, cosinus(embedding(intérêts), embedding(ressource)))', ['Premier téléchargement et chargement plus coûteux.', 'Le modèle tronque les textes au nombre de tokens qu’il accepte.', 'Les recommandations dépendent de la qualité des métadonnées.'], semantic=True),
    entry('embeddings_mmr', 'Sentence Transformers + MMR', EmbeddingsMMR(), 'Associer proximité sémantique et diversité.', ['Calculer les scores sémantiques.', 'Retenir un ensemble de candidats.', 'Appliquer MMR avec la similarité sémantique entre ressources.'], 'MMR(i) = λ × cosinus(profil, i) − (1 − λ) × max(cosinus(i, sélection))', ['Même modèle et mêmes limites que la variante embeddings.', 'Une diversité sémantique ne garantit pas une progression pédagogique.'], MMR, semantic=True),
    entry('hybrid_content_mmr', 'TF-IDF + embeddings + MMR', HybridContentMMR(), 'Fusionner les représentations lexicales et sémantiques avant diversification.', ['Calculer les scores lexicaux et sémantiques entre 0 et 1.', 'Combiner les scores avec le poids α.', 'Combiner de la même façon les similarités entre contenus.', 'Appliquer MMR sur les meilleurs candidats de la fusion.'], 'pertinence = α × TF-IDF + (1 − α) × embeddings ; puis MMR', ['Cette hybridation reste basée sur le contenu : aucun filtrage collaboratif.', 'Les cosinus ne sont pas des probabilités calibrées.', 'Les poids doivent être évalués sur un jeu de validation.'], {**MMR, 'alpha': {'default': .5, 'min': 0, 'max': 1, 'label': 'α lexical', 'help': '1 = lexical uniquement ; 0 = sémantique uniquement. La variante utilise le modèle sémantique dans les deux cas.'}}, semantic=True),
    entry('item_knn', 'Item-KNN', ItemKNN(), '« Les apprenants qui ont suivi cette ressource ont aussi suivi… »', ['Résumer chaque couple apprenant/ressource par un score d’engagement entre 0 et 1.', 'Comparer les ressources par cosinus de leurs colonnes, amorti si peu d’apprenants sont communs.', 'Pour chaque ressource nouvelle, garder ses voisines les plus proches dans l’historique de l’apprenant.', 'Additionner similarité × engagement, puis trier.'], 'score(u, i) = Σ sim(i, j) × r(u, j), pour j parmi les k voisines de i suivies par u', COLLABORATIVE_LIMITS, {'neighbours': NEIGHBOURS, 'shrinkage': SHRINKAGE}, family='collaborative', interactions=True, inputs=ENGAGEMENT, companions=('interactions.py',)),
    entry('user_knn', 'User-KNN', UserKNN(), 'S’appuyer sur les apprenants au parcours le plus proche.', ['Construire la matrice d’engagement apprenants × ressources.', 'Mesurer le cosinus entre l’apprenant et les autres, amorti si peu de ressources sont communes.', 'Garder les k plus proches.', 'Faire la moyenne de leurs engagements, pondérée par la similarité.'], 'score(u, i) = Σ sim(u, v) × r(v, i) / Σ sim(u, v), pour v parmi les k voisins de u', [*COLLABORATIVE_LIMITS, 'Plus sensible que Item-KNN aux historiques très courts.'], {'neighbours': NEIGHBOURS, 'shrinkage': SHRINKAGE}, family='collaborative', interactions=True, inputs=ENGAGEMENT, companions=('interactions.py',)),
    entry('svd', 'SVD (factorisation de matrice)', SVD(), 'Découvrir des axes de goût latents dans les parcours.', ['Construire la matrice d’engagement ; une absence d’interaction vaut 0.', 'La réduire à quelques facteurs par SVD tronquée, avec une graine fixe.', 'Projeter l’historique de l’apprenant sur ces facteurs, puis le reconstruire.', 'Trier les ressources nouvelles par valeur reconstruite.'], 'R ≈ U Σ Vᵀ ; score(u, i) = r(u) · V · V(i)ᵀ', [*COLLABORATIVE_LIMITS, 'Les facteurs ne sont pas directement interprétables.', 'Une absence d’interaction est traitée comme un intérêt nul, ce qui est une approximation.'], {'factors': {'default': 8, 'min': 1, 'max': 64, 'integer': True, 'label': 'Facteurs latents', 'help': 'Limité automatiquement par le nombre d’apprenants et de ressources.'}}, family='collaborative', interactions=True, inputs=ENGAGEMENT, companions=('interactions.py',)),
    entry('pedagogical_rules', 'Règles pédagogiques', PedagogicalRules(), 'Proposer la suite logique du parcours, sans apprentissage automatique.', ['Exclure les vidéos terminées (couverture ≥ 90 %).', 'Cours : 1 pour une vidéo entamée ou la prochaine du cours, 0,5 pour le reste d’un cours commencé.', 'Niveau : 1 si identique au niveau déclaré, 0,5 pour un niveau d’écart, 0 pour deux.', 'Intérêts : 1 si un mot du profil figure dans le thème ou les mots-clés.', 'Faire la moyenne pondérée des règles applicables.'], 'score = Σ poids × règle / Σ poids des règles applicables', ['Aucun signal (historique, niveau, intérêts) : repli explicite sur la popularité.', 'Les règles et leurs poids sont des hypothèses à évaluer.'], {'course_weight': weight(.5, 'Poids cours', 'Continuer un cours commencé.'), 'level_weight': weight(.25, 'Poids niveau', 'Correspondance avec le niveau déclaré.'), 'interest_weight': weight(.25, 'Poids intérêts', 'Correspondance avec les intérêts déclarés.')}, family='filtering', interactions=True, inputs='Historique de visionnage, ordre des vidéos dans les cours, niveau et intérêts déclarés.', companions=('interactions.py', 'text_features.py')),
    entry('hybrid_weighted', 'Fusion pondérée', HybridWeighted(), 'Réunir contenu, comportements collectifs et règles pédagogiques.', ['Calculer les scores TF-IDF, Item-KNN et règles pédagogiques.', 'Ramener chaque signal entre 0 et 1 en divisant par son maximum.', 'Faire la moyenne pondérée ; un signal absent cède son poids aux autres.', 'Exclure les vidéos terminées, puis trier.'], 'score = (a × contenu + b × collaboratif + c × règles) / (somme des poids actifs)', ['Un nouvel apprenant reçoit des résultats fondés sur ses intérêts et son niveau ; sans aucun signal, repli sur la popularité.', 'Les poids initiaux sont des choix raisonnables, pas des valeurs optimisées.', 'Item-KNN y utilise ses réglages par défaut.'], {'content_weight': weight(.4, 'Poids contenu', 'TF-IDF sur les intérêts déclarés.'), 'collaborative_weight': weight(.4, 'Poids collaboratif', 'Item-KNN sur les interactions.'), 'rules_weight': weight(.2, 'Poids règles', 'Cours, niveau et intérêts.')}, family='hybrid', interactions=True, inputs='Intérêts et niveau déclarés, métadonnées des ressources et interactions de tous les apprenants.', companions=('item_knn.py', 'rules.py', 'interactions.py', 'text_features.py')),
    entry('popular', 'Popularité', Popular(), 'Nombre d’utilisateurs distincts ayant interagi.', ['Compter les utilisateurs distincts par ressource active.', 'Trier par ce nombre, puis identifiant.'], 'score(i) = nombre d’utilisateurs distincts', ['Non personnalisé ; les administrateurs de test sont compris.'], family='baselines'),
    entry('content', 'Similarité lexicale historique', LegacyContent(), 'Référence Jaccard conservée pour compatibilité avec les premières versions.', ['Comparer les ensembles de mots du profil et de chaque ressource.'], 'Jaccard(A, B) = |A ∩ B| / |A ∪ B|', ['Pas de pondération TF-IDF ni de compréhension sémantique.'], family='baselines'),
]
REGISTRY = {row['id']: row for row in ENTRIES}


def describe(row, include_source=False):
    result = {k: v for k, v in row.items() if k not in ('algorithm', 'companions')}
    state = encoder.status()
    result['available'] = not row['semantic'] or state['state'] == 'ready'
    result['model_status'] = state if row['semantic'] else None
    if include_source:
        own_file = row['algorithm'].__class__.__module__.rsplit('.', 1)[-1] + '.py'
        companions = [*row['companions'], 'base.py']
        if row['id'] in ('tfidf', 'tfidf_mmr', 'hybrid_content_mmr'):
            companions.append('text_features.py')
        if 'lambda' in row['parameters']:
            companions.append('mmr.py')
        if row['semantic']:
            companions.append('semantic.py')
        companions.append('popular.py')
        # Only files derived from this fixed registry are readable. No client paths.
        root = Path(__file__).resolve().parent
        result['sources'] = [{'path': 'app/recommenders/' + filename, 'content': (root / filename).read_text(encoding='utf-8')} for filename in dict.fromkeys([own_file, *companions])]
    return result
