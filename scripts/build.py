

"""Build GitHub Pages without exposing API credentials or committing API data."""
import os, json, re, sys, shutil, subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from html import escape
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / '_site'
HANDLE = '@WelintonLive'
# Videos confirmed in the channel's Videos tab by the site owner.
# Also used when the automatically generated long-form playlist is unavailable.
CONFIRMED_REGULAR_IDS = {'6Ui5aTLSYQo', 'F3W8k4nKGoE', 'rOox2RHm5uA'}

def api(resource, **params):
    key = os.environ.get('YOUTUBE_API_KEY')
    if not key: raise RuntimeError('Segredo YOUTUBE_API_KEY não configurado.')
    url = 'https://www.googleapis.com/youtube/v3/' + resource + '?' + urlencode({**params, 'key': key})
    try:
        with urlopen(url, timeout=25) as response:
            return json.load(response)
    except HTTPError as e:
        # Do not print URL, response body or credentials.
        raise RuntimeError(f'YouTube API: {resource}, HTTP {e.code}. Confira a chave, API e cotas.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f'YouTube API: não foi possível consultar {resource}.') from None

def duration_seconds(value):
    # ISO 8601 durations from YouTube contentDetails.
    m = re.fullmatch(r'P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', value or '')
    if not m:
        return 0
    days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds

def is_regular_video(v, classified=False):
    status = v.get('status', {})
    snippet = v.get('snippet', {})
    details = v.get('liveStreamingDetails') or {}
    vid = v.get('id')
    # Explicitly reject active/upcoming broadcasts; a finished premiere is OK.
    if (snippet.get('liveBroadcastContent') in ('live', 'upcoming')
            or (details.get('actualStartTime') and not details.get('actualEndTime'))):
        return False
    if not (valid_id(vid) and status.get('privacyStatus') == 'public'
            and status.get('embeddable') is not False
            and 'viewCount' in v.get('statistics', {})):
        return False
    if vid in CONFIRMED_REGULAR_IDS or classified:
        return True
    return (not details and duration_seconds(v.get('contentDetails', {}).get('duration')) > 180)


def playlist_ids(playlist):
    ids, token, seen = [], '', set()
    while True:
        params = dict(part='contentDetails', playlistId=playlist, maxResults=50)
        if token:
            params['pageToken'] = token
        page = api('playlistItems', **params)
        ids.extend(i['contentDetails']['videoId'] for i in page.get('items', []))
        token = page.get('nextPageToken')
        if not token:
            break
        if token in seen:
            raise RuntimeError('Paginação repetida.')
        seen.add(token)
    return list(dict.fromkeys(i for i in ids if valid_id(i)))


def video_details(ids):
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), 50):
        yield from api('videos', part='snippet,statistics,status,contentDetails,liveStreamingDetails',
                       id=','.join(ids[start:start+50])).get('items', [])


def video_record(v):
    return {'id': v['id'], 'title': v['snippet']['title'],
            'views': int(v['statistics']['viewCount'])}


def select_ranking(channel_id, uploads):
    # Always fetch the three manually verified regular videos directly, independent
    # of the channel upload and generated playlist pagination/classification.
    confirmed = {}
    for v in video_details(sorted(CONFIRMED_REGULAR_IDS)):
        vid = v.get('id')
        if vid not in CONFIRMED_REGULAR_IDS:
            continue
        if v.get('snippet', {}).get('channelId') != channel_id:
            continue
        if is_regular_video(v):
            confirmed[vid] = video_record(v)

Resposta concluída
