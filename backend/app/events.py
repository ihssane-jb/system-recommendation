"""Règles communes à la collecte en direct et à l’import JSON."""
import math
from typing import Literal, get_args

EventType = Literal['play', 'playing', 'pause', 'seek', 'rate_change', 'heartbeat', 'waiting', 'visibility_change', 'ended', 'resource_download']
EVENT_TYPES = frozenset(get_args(EventType))
MAX_INTERVAL = 60


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def event_error(event_type, position, payload, duration):
    """Motif de rejet d’un événement, ou None s’il est valide."""
    error = None
    if position > duration + 2:
        error = 'Position hors limites'
    if event_type in ('heartbeat', 'seek'):
        a, b = payload.get('from_seconds'), payload.get('to_seconds')
        if any(not number(v) or v < 0 or v > duration + 2 for v in (a, b)):
            error = 'Intervalle invalide'
        elif event_type == 'heartbeat' and (b < a or b - a > MAX_INTERVAL):
            error = 'Intervalle de lecture invalide'
    if event_type == 'rate_change' and any(not number(payload.get(k)) or not 0.25 <= payload[k] <= 4 for k in ('from_rate', 'to_rate')):
        error = 'Vitesse invalide'
    return error


def safe_payload(payload):
    """Ne conserver que les champs connus : aucun texte libre à l’import ni à l’export."""
    clean = {k: v for k, v in payload.items() if k in ('from_seconds', 'to_seconds', 'from_rate', 'to_rate') and number(v)}
    if type(payload.get('visible')) is bool:
        clean['visible'] = payload['visible']
    if payload.get('reason') in ('user', 'resume'):
        clean['reason'] = payload['reason']
    return clean
