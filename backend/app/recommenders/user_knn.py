import numpy as np

from .base import Ranking
from .interactions import learner_row, norms, top
from .popular import Popular


class UserKNN:
    def rank(self, context, limit, parameters):
        row = learner_row(context)
        if row is None:
            return Popular().rank(context, limit, parameters)
        matrix = context.interactions.matrix
        length = norms(context.interactions, 1)
        cosine = matrix @ matrix[row] / np.maximum(length * length[row], 1e-9)
        common = ((matrix > 0) & (matrix[row] > 0)).sum(axis=1)
        similarity = cosine * common / (common + parameters['shrinkage'])
        similarity[row] = 0
        # Tri stable : à égalité, l’ordre des identifiants d’apprenants décide.
        neighbours = [i for i in np.argsort(-similarity, kind='stable')[:parameters['neighbours']] if similarity[i] > 0]
        if not neighbours:
            return Popular().rank(context, limit, parameters)
        weights = similarity[neighbours]
        scores = weights @ matrix[neighbours] / weights.sum()
        order = top(context, scores, limit, set(np.flatnonzero(matrix[row])))
        if not order:
            return Popular().rank(context, limit, parameters)
        return Ranking(order, [float(scores[i]) for i in order], 'user_knn', 'Appréciées par des apprenants au parcours proche', {'neighbours_used': len(neighbours), 'learners': len(context.interactions.users)})
