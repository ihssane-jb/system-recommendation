import numpy as np

from .base import Ranking
from .interactions import learner_row, norms, top
from .popular import Popular


def item_knn_scores(context, neighbours, shrinkage):
    """Score de chaque ressource selon sa ressemblance avec celles déjà suivies par l’apprenant."""
    row = learner_row(context)
    if row is None:
        return None
    matrix = context.interactions.matrix
    seen = np.flatnonzero(matrix[row])
    length = norms(context.interactions, 0)
    present = (matrix > 0).astype(np.float32)
    # Uniquement les colonnes déjà vues : inutile de calculer toutes les paires du catalogue.
    dot = matrix.T @ matrix[:, seen]
    cosine = dot / np.maximum(np.outer(length, length[seen]), 1e-9)
    common = present.T @ present[:, seen]
    similarity = cosine * common / (common + shrinkage)
    # Une ressource n’est pas sa propre voisine.
    similarity[seen, np.arange(len(seen))] = 0
    if len(seen) > neighbours:
        weakest = np.argpartition(similarity, -neighbours, axis=1)[:, :-neighbours]
        np.put_along_axis(similarity, weakest, 0, axis=1)
    return similarity @ matrix[row, seen]


class ItemKNN:
    def rank(self, context, limit, parameters):
        scores = item_knn_scores(context, parameters['neighbours'], parameters['shrinkage'])
        if scores is None:
            return Popular().rank(context, limit, parameters)
        seen = set(np.flatnonzero(context.interactions.matrix[learner_row(context)]))
        order = top(context, scores, limit, seen)
        if not order:
            return Popular().rank(context, limit, parameters)
        return Ranking(order, [float(scores[i]) for i in order], 'item_knn', 'Suivies par les mêmes apprenants que vos ressources', {'history_size': len(seen), 'learners': len(context.interactions.users)})
