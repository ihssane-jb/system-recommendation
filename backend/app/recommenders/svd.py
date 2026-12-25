from functools import lru_cache

import numpy as np
from sklearn.decomposition import TruncatedSVD

from .base import Ranking
from .interactions import learner_row, top
from .popular import Popular


@lru_cache(maxsize=4)
def item_factors(data, factors):
    """Axes latents des ressources (k × ressources), ou None si les données sont insuffisantes."""
    count = min(factors, min(data.matrix.shape) - 1)
    if count < 1:
        return None
    model = TruncatedSVD(n_components=count, random_state=0).fit(data.matrix)
    significant = int((model.singular_values_ > 1e-5 * model.singular_values_[0]).sum())
    # À rang complet, la matrice est reproduite à l’identique : aucun contenu nouveau n’apparaîtrait.
    if significant < count:
        significant -= 1
    return model.components_[:significant] if significant else None


class SVD:
    def rank(self, context, limit, parameters):
        row = learner_row(context)
        components = item_factors(context.interactions, parameters['factors']) if row is not None else None
        if components is None:
            return Popular().rank(context, limit, parameters)
        history = context.interactions.matrix[row]
        scores = (history @ components.T) @ components
        order = top(context, scores, limit, set(np.flatnonzero(history)))
        if not order:
            return Popular().rank(context, limit, parameters)
        return Ranking(order, [float(scores[i]) for i in order], 'svd', 'Goûts latents estimés par factorisation de matrice', {'factors_used': len(components), 'learners': len(context.interactions.users)})
