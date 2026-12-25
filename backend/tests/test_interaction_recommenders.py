from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import select

from app.db import User
from app.recommenders.interactions import build, engagement
from app.recommenders.service import recommend
from test_analytics import promote
from test_api import client

METHODS = ['item_knn', 'user_knn', 'svd', 'pedagogical_rules', 'hybrid_weighted']
COLLABORATIVE = METHODS[:3]


def resource(id_, topic='Divers', level='Débutant', course=None, position=0):
    return SimpleNamespace(id=id_, title=id_, topic=topic, tags=[], description='', level=level, kind='video', duration=100, course_id=course, position=position)


def watched(user, id_, end=100):
    return user, id_, 'heartbeat', {'from_seconds': 0, 'to_seconds': end}


def run(id_, resources, events, user='moi', interests=(), level='', feedback=(), limit=6, popularity=None, **parameters):
    result = recommend(id_, resources, list(interests), popularity or {}, limit, parameters, user_id=user, level=level, interactions=lambda rows: build(rows, events, feedback))
    return result, [r.id for r, _ in result['ranked']]


CATALOGUE = [resource(i) for i in 'abcdef']
# Deux groupes : {a, b, c} et {d, e, f}. « moi » a suivi a et b.
GROUPS = [watched(u, i) for u, items in {'u1': 'abc', 'u2': 'abc', 'u3': 'def', 'u4': 'def', 'moi': 'ab'}.items() for i in items]


@pytest.mark.parametrize('id_', COLLABORATIVE)
def test_collaborative_methods_follow_the_similar_group(id_):
    result, ids = run(id_, CATALOGUE, GROUPS, popularity={'d': 99})
    assert result['effective_algorithm'] == id_
    assert ids == ['c']


@pytest.mark.parametrize('id_', COLLABORATIVE)
def test_collaborative_fallbacks(id_):
    for events in ([], [watched('moi', 'a')], [watched('u1', 'a')], [watched('moi', 'a'), watched('u1', 'd')]):
        result, ids = run(id_, CATALOGUE, events, popularity={'f': 3})
        assert result['fallback'] and ids[0] == 'f'


def test_item_knn_score_matches_formula():
    data = [resource('a'), resource('b')]
    events = [watched('moi', 'a'), watched('u1', 'a'), watched('u1', 'b')]
    result, ids = run('item_knn', data, events, shrinkage=1)
    # r = 0,6 partout ; cosinus(a, b) = 1/√2 ; un apprenant commun amorti par 1/(1+1).
    assert ids == ['b']
    assert result['ranked'][0][1] == pytest.approx(.6 / np.sqrt(2) / 2, abs=1e-5)


def test_engagement_bounds_and_negative_feedback():
    assert engagement('video', 1, 5, True, True) == pytest.approx(1)
    assert engagement('video', 1, 0, False, False) == pytest.approx(.15)
    assert engagement('file', 0, 0, False, None) == pytest.approx(.4)


def test_rules_next_video_completed_excluded_and_level():
    course = [resource(f'v{n}', course='c', position=n) for n in range(1, 5)] + [resource('z', level='Avancé')]
    _, ids = run('pedagogical_rules', course, [watched('moi', 'v1')], level='Débutant')
    assert ids[0] == 'v2' and 'v1' not in ids
    _, ids = run('pedagogical_rules', course, [watched('moi', 'v1'), watched('moi', 'v2', 50)])
    assert ids[:2] == ['v2', 'v3']
    _, ids = run('pedagogical_rules', course, [], level='Avancé')
    assert ids[0] == 'z'
    result, _ = run('pedagogical_rules', course, [])
    assert result['fallback']


def test_hybrid_combines_and_redistributes_weights():
    data = [*CATALOGUE, resource('g', topic='Algèbre')]
    result, ids = run('hybrid_weighted', data, GROUPS, interests=['algèbre'])
    assert set(ids) == {'c', 'g'}
    assert set(result['metadata']['weights_used']) == {'content', 'collaborative', 'rules'}
    result, ids = run('hybrid_weighted', data, [], interests=['algèbre'])
    assert ids == ['g'] and 'collaborative' not in result['metadata']['weights_used']
    assert run('hybrid_weighted', data, [])[0]['fallback']


def test_parameters_must_be_valid():
    for parameters in ({'neighbours': 2.5}, {'neighbours': 0}, {'inconnu': 1}):
        with pytest.raises(ValueError):
            run('item_knn', CATALOGUE, GROUPS, **parameters)


def test_api_uses_live_data_and_participant_preview(client):
    promote(client)
    row = lambda user, id_: {'user': user, 'resource_id': id_, 'event_type': 'view', 'occurred_at': '2026-12-01T10:00:00Z', 'to_seconds': 300}
    client.post('/admin/imports/interactions', json=[row('demo@example.com', 'video-1'), row('a@b.fr', 'video-1')])
    assert client.get('/recommendations?algorithm=item_knn').json()['fallback']
    # Une nouvelle interaction invalide la matrice en mémoire.
    client.post('/admin/imports/interactions', json=[row('a@b.fr', 'video-2')])
    for id_ in COLLABORATIVE[:2]:
        assert [r['id'] for r in client.get('/recommendations?algorithm=' + id_).json()['items']] == ['video-2']
    with client.app.state.sessions() as db:
        db.scalar(select(User).where(User.email == 'a@b.fr')).level = 'Débutant'
        db.commit()
    participant = client.get('/admin/participants').json()[0]
    for id_ in METHODS:
        detail = client.get('/admin/algorithms/' + id_).json()
        assert detail['sources'][0]['path'].endswith(('knn.py', 'svd.py', 'rules.py', 'hybrid_weighted.py'))
        assert client.post(f'/admin/algorithms/{id_}/preview', json={'participant': participant['participant']}).status_code == 200
        assert client.post(f'/admin/algorithms/{id_}/preview', json={}).json()['fallback']
    assert client.post('/admin/algorithms/item_knn/preview', json={'participant': 'x'}).status_code == 404
    assert client.patch('/me/profile', json={'interests': [], 'level': 'Avancé'}).json()['level'] == 'Avancé'
    assert client.patch('/me/profile', json={'interests': ['a']}).json()['level'] == 'Avancé'
    assert client.patch('/me/profile', json={'interests': [], 'level': 'Expert'}).status_code == 422
