from .base import Ranking
from .interactions import top
from .item_knn import item_knn_scores
from .popular import Popular
from .rules import history, rule_scores
from .text_features import lexical_features


class HybridWeighted:
    def rank(self, context, limit, parameters):
        signals = {
            'content': lexical_features(context)[0] if context.profile.strip() else None,
            'collaborative': item_knn_scores(context, 20, 1),
            'rules': rule_scores(context, .5, .25, .25),
        }
        # Chaque signal est ramené à [0, 1] ; un signal absent cède son poids aux autres.
        active = {}
        for name, scores in signals.items():
            weight = parameters[name + '_weight']
            if weight and scores is not None and scores.max() > 1e-6:
                active[name] = (weight, scores / scores.max())
        if not active:
            return Popular().rank(context, limit, parameters)
        total = sum(weight for weight, _ in active.values())
        scores = sum(weight * values for weight, values in active.values()) / total
        order = top(context, scores, limit, history(context)[1])
        if not order:
            return Popular().rank(context, limit, parameters)
        metadata = {'weights_used': {name: weight / total for name, (weight, _) in active.items()}}
        metadata |= {name + '_scores': [float(values[i]) for i in order] for name, (_, values) in active.items()}
        return Ranking(order, [float(scores[i]) for i in order], 'hybrid_weighted', 'Combine vos intérêts, les parcours similaires et la suite de vos cours', metadata)
