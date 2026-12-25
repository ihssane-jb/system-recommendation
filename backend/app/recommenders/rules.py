import re
import unicodedata

import numpy as np

from .base import Ranking
from .interactions import top
from .popular import Popular
from .text_features import STOP_WORDS

LEVELS = {'Débutant': 0, 'Intermédiaire': 1, 'Avancé': 2}


def words(text):
    plain = unicodedata.normalize('NFKD', text.lower()).encode('ascii', 'ignore').decode()
    return set(re.findall(r'\w+', plain)) - set(STOP_WORDS)


def history(context):
    """(scores d’engagement, vidéos terminées) de l’apprenant ; vide sans historique."""
    data = context.interactions
    row = data.row(context.user_id) if data is not None else None
    if row is None:
        return np.zeros(len(context.ids)), frozenset()
    return data.matrix[row], data.completed.get(context.user_id, frozenset())


def course_scores(context, engaged, completed):
    """1 : vidéo entamée ou prochaine du cours ; 0,5 : autre contenu d’un cours commencé."""
    scores = np.zeros(len(context.ids))
    by_course = {}
    for i, course in enumerate(context.courses):
        if course:
            by_course.setdefault(course, []).append(i)
    for items in by_course.values():
        items.sort(key=lambda i: (context.positions[i], context.ids[i]))
        started = [n for n, i in enumerate(items) if engaged[i] > 0]
        if not started:
            continue
        scores[items] = .5
        following = next((i for i in items[started[-1] + 1:] if i not in completed), None)
        if following is not None:
            scores[following] = 1
    for i in np.flatnonzero(engaged):
        if context.kinds[i] == 'video':
            scores[i] = 1
    return scores


def rule_scores(context, course_weight, level_weight, interest_weight):
    """Score pondéré des règles ayant un signal pour cet apprenant, ou None si aucune n’en a."""
    engaged, completed = history(context)
    parts = []
    if engaged.any():
        parts.append((course_weight, course_scores(context, engaged, completed)))
    if context.level in LEVELS:
        gaps = [abs(LEVELS[level] - LEVELS[context.level]) if level in LEVELS else 1 for level in context.levels]
        parts.append((level_weight, np.array([1 - gap / 2 for gap in gaps])))
    profile = words(context.profile)
    if profile:
        parts.append((interest_weight, np.array([1. if profile & words(subject) else 0. for subject in context.subjects])))
    total = sum(weight for weight, _ in parts)
    if not total:
        return None
    return sum(weight * scores for weight, scores in parts) / total


class PedagogicalRules:
    def rank(self, context, limit, parameters):
        scores = rule_scores(context, parameters['course_weight'], parameters['level_weight'], parameters['interest_weight'])
        completed = history(context)[1]
        order = top(context, scores, limit, completed) if scores is not None else []
        if not order:
            return Popular().rank(context, limit, parameters)
        return Ranking(order, [float(scores[i]) for i in order], 'pedagogical_rules', 'Suite de vos cours, niveau et centres d’intérêt', {'completed_excluded': len(completed)})
