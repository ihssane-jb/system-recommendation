import json
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import Event, Feedback, User, now
from app.main import create_app
from test_analytics import promote
from test_api import client, make_event

URL = '/admin/imports/interactions'
SAMPLE = json.loads((Path(__file__).resolve().parents[2] / 'docs/exemples/interactions.json').read_text(encoding='utf-8'))


def count(client, model):
    with client.app.state.sessions() as db:
        return db.scalar(select(func.count()).select_from(model))


def test_sample_dry_run_import_display_and_replay(client):
    assert client.post(URL, json=SAMPLE).status_code == 403
    promote(client)
    report = client.post(URL + '?dry_run=true', json=SAMPLE).json()
    assert report['dry_run'] and report['rejected'] == 0 and report['created_users'] == 3
    assert (count(client, Event), count(client, Feedback), count(client, User)) == (0, 0, 1)
    imported = client.post(URL, json=SAMPLE).json()
    assert imported['accepted'] == report['accepted'] == count(client, Event)
    assert imported['feedback'] == count(client, Feedback) == 2
    overview = client.get('/admin/analytics').json()
    video = next(v for v in overview['videos'] if v['resource_id'] == 'video-1')
    assert (video['learners'], video['opens'], video['favorites'], video['replayed_seconds']) == (2, 2, 1, 60)
    assert overview['quality']['imported_events'] == imported['accepted']
    assert overview['quality']['clock_skew_events'] == 0
    assert overview['quality']['duplicate_sequences'] == 0
    learner = client.get('/admin/analytics/learners').json()[0]
    history = client.get('/admin/analytics/learners/' + learner['participant']).json()['history']
    assert history[0]['source'] == 'import' and history == sorted(history, key=lambda e: e['occurred_at'])
    again = client.post(URL, json=SAMPLE).json()
    assert (again['accepted'], again['duplicate'], again['created_users']) == (0, imported['accepted'], 0)
    # Les comptes créés n’ont pas de mot de passe connu, et la connexion échoue proprement.
    assert client.post('/auth/login', json={'email': 'alice@exemple.fr', 'password': 'x'}).status_code == 401


def test_invalid_rows_are_reported_and_valid_rows_kept(client):
    promote(client)
    base = {'user': 'demo@example.com', 'resource_id': 'video-1', 'occurred_at': '2026-12-01T10:00:00', 'event_type': 'play'}
    rows = [base, 'texte', {**base, 'user': None}, {**base, 'resource_id': 'absente'}, {**base, 'event_type': 'danse'}, {**base, 'position_seconds': 9999}, {**base, 'occurred_at': (now() + timedelta(days=9)).isoformat()}, {**base, 'event_type': 'heartbeat', 'from_seconds': 0, 'to_seconds': 90}, {**base, 'event_type': 'view', 'from_seconds': 50, 'to_seconds': 20}, {**base, 'user': 'inconnu'}]
    report = client.post(URL + '?create_users=false', json=rows).json()
    assert (report['accepted'], report['rejected'], report['created_users']) == (1, 9, 0)
    assert [e['index'] for e in report['errors']] == list(range(1, 10))
    for body in ({}, [], {'events': 'x'}):
        assert client.post(URL, json=body).status_code == 422
    assert client.post(URL, json=[base] * 50001).status_code == 413


def test_export_reimported_here_and_elsewhere(client, tmp_path):
    promote(client)
    session = client.post('/resources/video-1/sessions').json()['session_id']
    client.post('/events/batch', json={'events': [make_event(session, 0, 30), make_event(session, 30, 50, sequence=2)]})
    export = client.get('/admin/exports').json()
    here = client.post(URL, json=export).json()
    assert (here['accepted'], here['duplicate'], here['created_users']) == (0, 2, 0)
    with TestClient(create_app('sqlite:///' + str(tmp_path / 'other.db'))) as other:
        other.headers['Authorization'] = 'Bearer ' + other.post('/auth/login', json={'email': 'demo@example.com', 'password': 'test-password-long-enough'}).json()['access_token']
        promote(other)
        assert other.post(URL, json=export).json()['accepted'] == 2
        again = other.post(URL, json=export).json()
        assert (again['accepted'], again['duplicate'], again['created_users']) == (0, 2, 0)


def test_newer_platform_feedback_wins(client):
    promote(client)
    client.put('/resources/video-1/feedback', json={'favorite': True, 'useful': True})
    row = {'user': 'demo@example.com', 'resource_id': 'video-1', 'occurred_at': '2026-01-01T10:00:00Z', 'event_type': 'useful', 'value': False}
    client.post(URL, json=[row])
    assert client.get('/resources/video-1/feedback').json() == {'useful': True, 'favorite': True}
