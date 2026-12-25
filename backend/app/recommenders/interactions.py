"""Matrice d’engagement apprenant × ressource, partagée par les méthodes collaboratives."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..metrics import coverage

COMPLETED = .9


@dataclass(frozen=True, eq=False)
class Interactions:
    users: tuple[str, ...]
    matrix: np.ndarray  # apprenants × ressources, scores entre 0 et 1
    completed: dict  # apprenant -> indices des vidéos terminées

    def row(self, user_id):
        return self.users.index(user_id) if user_id in self.users else None


def engagement(kind, covered, repeated, favorite, useful):
    """Score d’engagement entre 0 et 1. Les répétitions pèsent peu : elles ne prouvent ni intérêt ni difficulté.

    Ouverture 0,1 · couverture jusqu’à 0,5 (document ouvert : 0,3) · revisionnage jusqu’à 0,1
    · favori 0,15 · utile 0,15. Un avis « pas encore utile » divise le total par 4.
    """
    score = .1 + (.5 * covered if kind == 'video' else .3) + .1 * min(1, repeated) + .15 * favorite + .15 * (useful is True)
    return score * (.25 if useful is False else 1)


def build(resources, events, feedback):
    """events : (user_id, resource_id, type, payload) ; feedback : (user_id, resource_id, useful, favorite)."""
    index = {r.id: i for i, r in enumerate(resources)}
    played, opinions = defaultdict(list), {}
    for user_id, resource_id, type_, payload in events:
        if resource_id not in index:
            continue
        intervals = played[user_id, resource_id]
        if type_ == 'heartbeat':
            intervals.append((payload['from_seconds'], payload['to_seconds']))
    for user_id, resource_id, useful, favorite in feedback:
        if resource_id in index and (useful is not None or favorite):
            opinions[user_id, resource_id] = (useful, favorite)
    pairs = set(played) | set(opinions)
    users = tuple(sorted({u for u, _ in pairs}))
    rows = {u: i for i, u in enumerate(users)}
    matrix = np.zeros((len(users), len(resources)), dtype=np.float32)
    completed = defaultdict(set)
    for user_id, resource_id in pairs:
        resource = resources[index[resource_id]]
        intervals = played.get((user_id, resource_id), [])
        watched = coverage(intervals, resource.duration)
        repeated = max(0, sum(b - a for a, b in intervals) - watched['covered_seconds']) / resource.duration if resource.duration else 0
        useful, favorite = opinions.get((user_id, resource_id), (None, False))
        matrix[rows[user_id], index[resource_id]] = engagement(resource.kind, watched['coverage'], repeated, favorite, useful)
        if resource.kind == 'video' and watched['coverage'] >= COMPLETED:
            completed[user_id].add(index[resource_id])
    return Interactions(users, matrix, {u: frozenset(s) for u, s in completed.items()})


def learner_row(context):
    """Ligne de l’apprenant, ou None s’il n’a pas d’historique ou s’il est seul."""
    data = context.interactions
    if data is None or len(data.users) < 2:
        return None
    return data.row(context.user_id)


def top(context, scores, limit, excluded):
    """Meilleurs scores strictement positifs, hors contenus exclus ; ordre déterministe."""
    order = [i for i in range(len(context.ids)) if scores[i] > 1e-6 and i not in excluded]
    return sorted(order, key=lambda i: (-float(scores[i]), context.ids[i]))[:limit]


@lru_cache(maxsize=4)
def norms(data, axis):
    return np.linalg.norm(data.matrix, axis=axis)
