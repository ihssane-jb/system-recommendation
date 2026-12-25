"""Client minimal de l’API YouTube Data v3. La clé reste côté serveur."""
import os
import re
from urllib.parse import parse_qs, urlparse

import httpx

API = 'https://www.googleapis.com/youtube/v3/'
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
PLAYLIST_ID = re.compile(r'[A-Za-z0-9_-]{12,64}')
MAX_PLAYLIST = 200
MAX_DURATION = 86400


class YouTubeError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def configured():
    return bool(os.getenv('YOUTUBE_API_KEY', '').strip())


def parse_reference(text):
    """Lien ou identifiant -> ('video' | 'playlist', id). Un lien watch?v=…&list=… désigne la playlist."""
    text = text.strip()
    if VIDEO_ID.fullmatch(text):
        return 'video', text
    if re.fullmatch(r'(PL|UU|FL|OL)[A-Za-z0-9_-]{10,62}', text):
        return 'playlist', text
    url = urlparse(text if '://' in text else 'https://' + text)
    host = (url.hostname or '').lower()
    for prefix in ('www.', 'm.', 'music.'):
        host = host.removeprefix(prefix)
    if host not in ('youtube.com', 'youtu.be', 'youtube-nocookie.com'):
        return None
    query = parse_qs(url.query)
    playlist = query.get('list', [''])[0]
    # Les « mix » (RD…) et listes privées (WL, LL) ne sont pas lisibles par l’API.
    if PLAYLIST_ID.fullmatch(playlist) and not playlist.startswith('RD'):
        return 'playlist', playlist
    parts = [p for p in url.path.split('/') if p]
    if host == 'youtu.be':
        video = parts[0] if parts else ''
    elif len(parts) == 2 and parts[0] in ('embed', 'shorts', 'live', 'v'):
        video = parts[1]
    else:
        video = query.get('v', [''])[0]
    return ('video', video) if VIDEO_ID.fullmatch(video) else None


def parse_duration(value):
    match = re.fullmatch(r'P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', value or '')
    if not match:
        return 0
    return sum(int(n or 0) * unit for n, unit in zip(match.groups(), (604800, 86400, 3600, 60, 1)))


def call(path, **params):
    if not configured():
        raise YouTubeError(503, 'Clé YouTube absente : définissez YOUTUBE_API_KEY dans .env puis redémarrez l’API')
    try:
        # Clé en en-tête, jamais dans l’URL : elle n’apparaît pas dans les journaux.
        response = httpx.get(API + path, params=params, headers={'X-Goog-Api-Key': os.environ['YOUTUBE_API_KEY'].strip()}, timeout=15)
    except httpx.HTTPError:
        raise YouTubeError(503, 'YouTube est injoignable ; réessayez')
    if response.is_success:
        return response.json()
    try:
        error = response.json()['error']
        reasons = {e.get('reason') for e in error.get('errors', [])} | {d.get('reason') for d in error.get('details', [])}
    except (ValueError, KeyError, TypeError, AttributeError):
        reasons = set()
    if reasons & {'quotaExceeded', 'dailyLimitExceeded', 'rateLimitExceeded', 'RATE_LIMIT_EXCEEDED'}:
        raise YouTubeError(429, 'Quota YouTube atteint ; réessayez plus tard ou collez directement un lien')
    if reasons & {'keyInvalid', 'API_KEY_INVALID'}:
        raise YouTubeError(503, 'Clé YouTube invalide : vérifiez YOUTUBE_API_KEY')
    if response.status_code == 403 and 'playlistItemsNotAccessible' not in reasons:
        raise YouTubeError(503, 'Accès refusé par YouTube : activez « YouTube Data API v3 » et vérifiez les restrictions de la clé')
    if response.status_code in (403, 404):
        raise YouTubeError(404, 'Contenu YouTube introuvable ou privé')
    raise YouTubeError(502, 'Réponse inattendue de YouTube')


def video_json(item):
    snippet, status = item['snippet'], item.get('status', {})
    duration = parse_duration(item.get('contentDetails', {}).get('duration'))
    problem = None
    if status.get('privacyStatus') == 'private':
        problem = 'Vidéo privée'
    elif status.get('embeddable') is False:
        problem = 'Lecture intégrée interdite par l’auteur'
    elif snippet.get('liveBroadcastContent') in ('live', 'upcoming') or duration <= 0:
        problem = 'Direct ou durée inconnue'
    elif duration > MAX_DURATION:
        problem = 'Vidéo de plus de 24 heures'
    return {'youtube_id': item['id'], 'title': snippet['title'], 'description': snippet.get('description', ''), 'channel': snippet.get('channelTitle', ''), 'tags': snippet.get('tags', []), 'duration': duration, 'thumbnail': f"https://i.ytimg.com/vi/{item['id']}/mqdefault.jpg", 'problem': problem}


def videos(ids):
    """Détails dans l’ordre demandé ; les vidéos supprimées sont absentes du résultat."""
    ids, found = list(dict.fromkeys(ids)), {}
    for start in range(0, len(ids), 50):
        data = call('videos', part='snippet,contentDetails,status', id=','.join(ids[start:start + 50]), maxResults=50)
        found.update({item['id']: video_json(item) for item in data.get('items', [])})
    return [found[id_] for id_ in ids if id_ in found]


def playlist(id_):
    items = call('playlists', part='snippet', id=id_).get('items', [])
    if not items:
        raise YouTubeError(404, 'Playlist YouTube introuvable ou privée')
    ids, token, total = [], None, 0
    while len(ids) < MAX_PLAYLIST:
        page = call('playlistItems', part='contentDetails', playlistId=id_, maxResults=50, **({'pageToken': token} if token else {}))
        ids += [item['contentDetails']['videoId'] for item in page.get('items', [])]
        total = page.get('pageInfo', {}).get('totalResults', len(ids))
        token = page.get('nextPageToken')
        if not token:
            break
    snippet = items[0]['snippet']
    ids = ids[:MAX_PLAYLIST]
    return {'title': snippet['title'], 'description': snippet.get('description', ''), 'videos': videos(ids), 'total': max(total, len(ids))}


def search(query):
    data = call('search', part='id', q=query, type='video', videoEmbeddable='true', safeSearch='strict', relevanceLanguage='fr', maxResults=12)
    return videos([item['id']['videoId'] for item in data.get('items', []) if item.get('id', {}).get('videoId')])
