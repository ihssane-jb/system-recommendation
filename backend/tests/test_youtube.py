import httpx
import pytest

from app import youtube
from test_analytics import promote
from test_api import client

KEY = 'cle-de-test'


def item(id_, **changes):
    return {'id': id_, 'snippet': {'title': 'Vidéo ' + id_, 'description': 'Description', 'channelTitle': 'Chaîne', 'tags': ['python', 'x' * 90, 'python'], **changes.pop('snippet', {})}, 'contentDetails': {'duration': changes.pop('duration', 'PT1M30S')}, 'status': {'embeddable': True, 'privacyStatus': 'public', **changes}}


CATALOGUE = {id_: item(id_) for id_ in ('aaaaaaaaaaa', 'bbbbbbbbbbb')} | {
    'noembed0000': item('noembed0000', embeddable=False),
    'live0000000': item('live0000000', duration='P0D', snippet={'liveBroadcastContent': 'live'}),
}


@pytest.fixture
def api(monkeypatch):
    calls = []
    def get(url, params, headers, timeout):
        path = url.rsplit('/', 1)[1]
        calls.append((path, params))
        assert headers == {'X-Goog-Api-Key': KEY} and KEY not in str(params)
        if path == 'videos':
            data = {'items': [CATALOGUE[i] for i in params['id'].split(',') if i in CATALOGUE]}
        elif path == 'playlists':
            data = {'items': [{'snippet': {'title': 'Ma playlist', 'description': 'Cours'}}] if params['id'] != 'PLinconnue000000' else []}
        elif path == 'playlistItems':
            second = params.get('pageToken') == 'suite'
            ids = ['bbbbbbbbbbb', 'supprimee00'] if second else ['aaaaaaaaaaa', 'noembed0000']
            data = {'items': [{'contentDetails': {'videoId': i}} for i in ids], 'pageInfo': {'totalResults': 4}, **({} if second else {'nextPageToken': 'suite'})}
        else:
            data = {'items': [{'id': {'videoId': 'aaaaaaaaaaa'}}]}
        return httpx.Response(200, json=data)
    monkeypatch.setenv('YOUTUBE_API_KEY', KEY)
    monkeypatch.setattr(youtube.httpx, 'get', get)
    return calls


@pytest.mark.parametrize('text,expected', [
    ('https://www.youtube.com/watch?v=aaaaaaaaaaa&t=30', ('video', 'aaaaaaaaaaa')),
    ('youtu.be/aaaaaaaaaaa?si=x', ('video', 'aaaaaaaaaaa')),
    ('https://m.youtube.com/shorts/aaaaaaaaaaa', ('video', 'aaaaaaaaaaa')),
    ('aaaaaaaaaaa', ('video', 'aaaaaaaaaaa')),
    ('https://www.youtube.com/playlist?list=PLabcdefghijkl', ('playlist', 'PLabcdefghijkl')),
    ('https://www.youtube.com/watch?v=aaaaaaaaaaa&list=PLabcdefghijkl', ('playlist', 'PLabcdefghijkl')),
    ('https://www.youtube.com/watch?v=aaaaaaaaaaa&list=RDaaaaaaaaaaa', ('video', 'aaaaaaaaaaa')),
    ('https://evil.example/watch?v=aaaaaaaaaaa', None),
    ('https://youtube.com.evil.example/watch?v=aaaaaaaaaaa', None),
    ('n’importe quoi', None),
])
def test_references(text, expected):
    assert youtube.parse_reference(text) == expected


def test_durations():
    assert [youtube.parse_duration(v) for v in ('PT1H2M3S', 'PT45S', 'P1DT1S', 'P0D', None, 'x')] == [3723, 45, 86401, 0, 0, 0]


def test_playlist_becomes_ordered_course(client, api):
    promote(client)
    preview = client.post('/admin/youtube/preview', json={'url': 'https://www.youtube.com/playlist?list=PLabcdefghijkl'}).json()
    assert (preview['kind'], preview['title'], preview['total']) == ('playlist', 'Ma playlist', 4)
    assert [v['youtube_id'] for v in preview['videos']] == ['aaaaaaaaaaa', 'noembed0000', 'bbbbbbbbbbb']
    assert preview['videos'][1]['problem']
    data = {'course_title': 'Python', 'video_ids': ['bbbbbbbbbbb', 'noembed0000', 'aaaaaaaaaaa', 'supprimee00'], 'topic': 'Programmation', 'level': 'Débutant'}
    result = client.post('/admin/youtube/import', json=data)
    assert result.status_code == 201
    result = result.json()
    assert result['created'] == 2 and len(result['skipped']) == 2
    rows = client.get('/resources?course_id=' + result['course_id']).json()
    assert [r['youtube_id'] for r in rows] == ['bbbbbbbbbbb', 'aaaaaaaaaaa']
    assert rows[0]['duration'] == 90 and rows[0]['tags'] == ['python']
    again = client.post('/admin/youtube/import', json={**data, 'course_id': result['course_id']}).json()
    assert again['created'] == 0 and len(again['skipped']) == 4
    assert client.get('/admin/youtube/search?q=python').json()['videos'][0]['youtube_id'] == 'aaaaaaaaaaa'
    # Modifier une ressource conserve sa place dans le cours.
    row = next(r for r in client.get('/admin/resources').json() if r['youtube_id'] == 'aaaaaaaaaaa')
    fields = {k: row[k] for k in ('title', 'description', 'topic', 'level', 'kind', 'duration', 'tags', 'course_id')}
    assert client.put('/admin/resources/' + row['id'], json={**fields, 'title': 'Nouveau titre'}).json()['position'] == row['position']
    other = client.post('/admin/youtube/import', json={**data, 'course_title': 'Autre'}).json()
    assert client.put('/admin/resources/' + row['id'], json={**fields, 'course_id': other['course_id']}).status_code == 409


def test_refused_imports_create_nothing(client, api):
    promote(client)
    data = {'course_title': 'Vide', 'video_ids': ['live0000000'], 'topic': 't', 'level': 'Débutant'}
    assert client.post('/admin/youtube/import', json=data).status_code == 422
    assert client.post('/admin/youtube/import', json={**data, 'course_title': ''}).status_code == 422
    assert client.post('/admin/youtube/import', json={**data, 'video_ids': ['a,b']}).status_code == 422
    assert client.get('/admin/courses').json() == []
    assert client.post('/admin/youtube/preview', json={'url': 'https://example.com'}).status_code == 422


def test_permissions_missing_key_and_api_errors(client, monkeypatch):
    monkeypatch.delenv('YOUTUBE_API_KEY', raising=False)
    assert client.get('/admin/youtube/status').status_code == 403
    assert client.post('/admin/youtube/preview', json={'url': 'aaaaaaaaaaa'}).status_code == 403
    promote(client)
    assert client.get('/admin/youtube/status').json() == {'configured': False}
    response = client.post('/admin/youtube/preview', json={'url': 'aaaaaaaaaaa'})
    assert response.status_code == 503 and 'YOUTUBE_API_KEY' in response.json()['detail']
    monkeypatch.setenv('YOUTUBE_API_KEY', KEY)
    for status, reason, expected in [(403, 'quotaExceeded', 429), (400, 'API_KEY_INVALID', 503), (403, 'accessNotConfigured', 503), (404, 'playlistNotFound', 404), (500, 'backendError', 502)]:
        monkeypatch.setattr(youtube.httpx, 'get', lambda *a, **k: httpx.Response(status, json={'error': {'errors': [{'reason': reason}]}}))
        response = client.post('/admin/youtube/preview', json={'url': 'aaaaaaaaaaa'})
        assert response.status_code == expected and KEY not in response.text
