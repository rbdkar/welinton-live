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

CONFIRMED_REGULAR_IDS = {'6Ui5aTLSYQo', 'F3W8k4nKGoE', 'rOox2RHm5uA'}

def api(resource, **params):
    key = os.environ.get('YOUTUBE_API_KEY')
    if not key: raise RuntimeError('Segredo YOUTUBE_API_KEY não configurado.')
    url = 'https://www.googleapis.com/youtube/v3/' + resource + '?' + urlencode({**params, 'key': key})
    try:
        with urlopen(url, timeout=25) as response:
            return json.load(response)
    except HTTPError as e:
        raise RuntimeError(f'YouTube API: {resource}, HTTP {e.code}. Confira a chave, API e cotas.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f'YouTube API: não foi possível consultar {resource}.') from None

def duration_seconds(value):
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
    
    confirmed = {}
    for v in video_details(sorted(CONFIRMED_REGULAR_IDS)):
        vid = v.get('id')
        if vid not in CONFIRMED_REGULAR_IDS:
            continue
        if v.get('snippet', {}).get('channelId') != channel_id:
            continue
        if is_regular_video(v):
            confirmed[vid] = video_record(v)
    print('Ranking v2: vídeos convencionais confirmados:', len(confirmed), '/ 3')
    for v in sorted(confirmed.values(), key=lambda x: -x['views']):
        print('Confirmado:', v['id'], '| visualizações:', v['views'])
    if set(confirmed) != CONFIRMED_REGULAR_IDS:
        print('::warning::Não foi possível validar todos os vídeos confirmados. Mantendo os três cards de reserva do HTML.')
        return []
    
    candidates = dict(confirmed)
    try:
        if not uploads.startswith('UU'):
            raise RuntimeError('Formato inesperado da playlist de uploads.')
        ids = playlist_ids('UULF' + uploads[2:])
        if not CONFIRMED_REGULAR_IDS.issubset(ids):
            raise RuntimeError('Playlist convencional não confirmada.')
        for v in video_details([i for i in ids if i not in confirmed]):
            if v.get('snippet', {}).get('channelId') == channel_id and is_regular_video(v, classified=True):
                candidates[v['id']] = video_record(v)
        print('Ranking v2: playlist convencional + vídeos confirmados.')
    except RuntimeError:
        print('::warning::Playlist convencional indisponível; usando uploads com filtro conservador.')
        try:
            ids = playlist_ids(uploads)
            for v in video_details([i for i in ids if i not in confirmed]):
                if v.get('snippet', {}).get('channelId') == channel_id and is_regular_video(v):
                    candidates[v['id']] = video_record(v)
        except RuntimeError:
            print('::warning::Não foi possível consultar todos os uploads. Usando somente os vídeos confirmados.')
    ranking = sorted(candidates.values(), key=lambda v: (-v['views'], v['id']))[:3]
    print('Ranking v2 selecionado:', ', '.join(f"{v['id']} ({v['views']})" for v in ranking))
    return ranking


def retrieve():
    items = api('channels', part='statistics,contentDetails', forHandle=HANDLE).get('items', [])
    if not items:
        raise RuntimeError('Canal não encontrado.')
    channel = items[0]
    stats = channel['statistics']
    uploads = channel['contentDetails']['relatedPlaylists']['uploads']
    videos = select_ranking(channel['id'], uploads)
    live = None
    try:
        results = api('search', part='snippet', channelId=channel['id'], type='video', eventType='live', maxResults=5).get('items', [])
        live_ids = [r['id']['videoId'] for r in results if r.get('id',{}).get('videoId')]
        if live_ids:
            for v in api('videos', part='snippet,liveStreamingDetails,status', id=','.join(live_ids)).get('items', []):
                d = v.get('liveStreamingDetails',{})
                if v.get('snippet',{}).get('liveBroadcastContent') == 'live' and d.get('actualStartTime') and not d.get('actualEndTime') and v.get('status',{}).get('privacyStatus') == 'public':
                    live = v['id']; break
    except RuntimeError as e:
        print('::warning::' + str(e) + ' Status de live indisponível.')
    return {'views':int(stats['viewCount']), 'subscribers':None if stats.get('hiddenSubscriberCount') else int(stats['subscriberCount']), 'videoCount':int(stats['videoCount']), 'videos':videos[:3], 'live':live}

def num(value):
    """Compact pt-BR counts; rank still uses the unrounded integer."""
    from decimal import Decimal, ROUND_HALF_UP
    n = max(0, int(value))
    if n < 1000:
        return str(n)
    divisor = 1000 if n < 1000000 else 1000000
    rounded = (Decimal(n) / divisor).quantize(Decimal('1') if divisor == 1000 and n >= 10000 else Decimal('0.1'), rounding=ROUND_HALF_UP)
    if divisor == 1000 and rounded >= 1000:
        divisor = 1000000
        rounded = (Decimal(n) / divisor).quantize(Decimal('1') if divisor == 1000 and n >= 10000 else Decimal('0.1'), rounding=ROUND_HALF_UP)
    label = format(rounded, 'f').removesuffix('.0').replace('.', ',')
    return label + (' mil' if divisor == 1000 else ' milhão' if rounded == 1 else ' milhões')
def valid_id(v): return isinstance(v,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',v))

def render(html, data, now):
    if not data: return html
    expiration = (now + timedelta(days=29)).isoformat()
    cards = []
    for rank,v in enumerate(data['videos'],1):
        if not valid_id(v['id']): continue
        id = v['id']; title = escape(v['title'],quote=True)
        cards.append(f'''<article class="video-card"><div class="video-image"><iframe id="youtube-{id}" name="youtube-{id}" src="https://www.youtube-nocookie.com/embed/{id}?rel=0&amp;playsinline=1" title="{title}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"></iframe></div><div class="video-text"><span class="rank">{rank:02}</span><div><h3><a href="https://www.youtube.com/watch?v={id}" target="_blank" rel="noopener noreferrer">{title}</a></h3><p>{num(v['views'])} visualizações</p></div></div></article>''')
    if cards:
        html, replaced = re.subn(r'<!-- VIDEO_GRID_START -->.*?<!-- VIDEO_GRID_END -->', lambda m: '<!-- VIDEO_GRID_START -->\n'+f'<div class="video-grid" data-api-expires="{expiration}">'+''.join(cards)+'</div>\n<!-- VIDEO_GRID_END -->', html, count=1, flags=re.S)
        if replaced != 1:
            raise RuntimeError('Marcadores do ranking ausentes: atualize index.html junto com scripts/build.py.')
    live = data.get('live')
    if valid_id(live):
        expires = (now+timedelta(minutes=40)).isoformat()
        html = html.replace('<!-- LIVE_STATUS -->',f'<a class="live-link" data-api-expires="{expires}" href="https://www.youtube.com/watch?v={live}" target="_blank" rel="noopener noreferrer"><span class="live-dot" aria-hidden="true"></span> Ao vivo · Assistir agora</a>')
    return html

def main():
    print("Welinton ranking v2 — consulta direta dos vídeos confirmados")
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for filename in ('index.html','404.html','styles.css','script.js','privacidade.html','configurar-url.py'):
        shutil.copy2(ROOT/filename, OUT/filename)
    (OUT/'.nojekyll').touch()
    shutil.copytree(ROOT/'assets',OUT/'assets')
    base = os.environ.get('SITE_URL','')
    if base: subprocess.run([sys.executable,str(OUT/'configurar-url.py'),base],check=True)
    (OUT/'configurar-url.py').unlink()
    try:
        data = retrieve()
    except (RuntimeError, KeyError, TypeError, ValueError) as e:
        print('::warning::' + (str(e) if isinstance(e,RuntimeError) else 'Resposta inesperada da API.') + ' Publicando a versão estática de reserva.')
        data = None
    p = OUT/'index.html'
    p.write_text(render(p.read_text(),data,datetime.now(timezone.utc)),encoding='utf-8')
    print('Site preparado. Dados do YouTube:', 'atualizados' if data else 'reserva estática')

if __name__ == '__main__': main()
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

def api(resource, **params):
    key = os.environ.get('YOUTUBE_API_KEY')
    if not key: raise RuntimeError('Segredo YOUTUBE_API_KEY não configurado.')
    url = 'https://www.googleapis.com/youtube/v3/' + resource + '?' + urlencode({**params, 'key': key})
    try:
        with urlopen(url, timeout=25) as response:
            return json.load(response)
    except HTTPError as e:
        raise RuntimeError(f'YouTube API: {resource}, HTTP {e.code}. Confira a chave, API e cotas.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f'YouTube API: não foi possível consultar {resource}.') from None

def duration_seconds(value):
    m = re.fullmatch(r'P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', value or '')
    if not m:
        return 0
    days, hours, minutes, seconds = (int(x or 0) for x in m.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds

def is_regular_video(v):
    status = v.get('status', {})
    snippet = v.get('snippet', {})
    return (status.get('privacyStatus') == 'public'
            and status.get('embeddable') is True
            and snippet.get('liveBroadcastContent') == 'none'
            and not v.get('liveStreamingDetails')
            and duration_seconds(v.get('contentDetails', {}).get('duration')) > 181
            and valid_id(v.get('id'))
            and 'viewCount' in v.get('statistics', {}))

def retrieve():
    items = api('channels', part='statistics,contentDetails', forHandle=HANDLE).get('items', [])
    if not items: raise RuntimeError('Canal não encontrado.')
    channel = items[0]
    stats = channel['statistics']
    uploads = channel['contentDetails']['relatedPlaylists']['uploads']
    ids, token, seen = [], '', set()
    while True:
        params = dict(part='contentDetails', playlistId=uploads, maxResults=50)
        if token: params['pageToken'] = token
        page = api('playlistItems', **params)
        ids.extend(i['contentDetails']['videoId'] for i in page.get('items', []))
        token = page.get('nextPageToken')
        if not token: break
        if token in seen: raise RuntimeError('Paginação repetida.')
        seen.add(token)
    ids = list(dict.fromkeys(ids))
    videos = []
    for start in range(0, len(ids), 50):
        for v in api('videos', part='snippet,statistics,status,contentDetails,liveStreamingDetails', id=','.join(ids[start:start+50])).get('items', []):
            if is_regular_video(v):
                videos.append({'id':v['id'], 'title':v['snippet']['title'], 'views':int(v['statistics']['viewCount'])})
    videos.sort(key=lambda v: (-v['views'], v['id']))
    live = None
    try:
        results = api('search', part='snippet', channelId=channel['id'], type='video', eventType='live', maxResults=5).get('items', [])
        live_ids = [r['id']['videoId'] for r in results if r.get('id',{}).get('videoId')]
        if live_ids:
            for v in api('videos', part='snippet,liveStreamingDetails,status', id=','.join(live_ids)).get('items', []):
                d = v.get('liveStreamingDetails',{})
                if v.get('snippet',{}).get('liveBroadcastContent') == 'live' and d.get('actualStartTime') and not d.get('actualEndTime') and v.get('status',{}).get('privacyStatus') == 'public':
                    live = v['id']; break
    except RuntimeError as e:
        print('::warning::' + str(e) + ' Status de live indisponível.')
    return {'views':int(stats['viewCount']), 'subscribers':None if stats.get('hiddenSubscriberCount') else int(stats['subscriberCount']), 'videoCount':int(stats['videoCount']), 'videos':videos[:3], 'live':live}

def num(value):
    """Compact pt-BR counts; rank still uses the unrounded integer."""
    from decimal import Decimal, ROUND_HALF_UP
    n = max(0, int(value))
    if n < 1000:
        return str(n)
    divisor = 1000 if n < 1000000 else 1000000
    rounded = (Decimal(n) / divisor).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    if divisor == 1000 and rounded >= 1000:
        divisor = 1000000
        rounded = (Decimal(n) / divisor).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    label = format(rounded, 'f').removesuffix('.0').replace('.', ',')
    return label + (' mil' if divisor == 1000 else ' milhão' if rounded == 1 else ' milhões')
def valid_id(v): return isinstance(v,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',v))

def render(html, data, now):
    if not data: return html
    expiration = (now + timedelta(days=29)).isoformat()
    cards = []
    for rank,v in enumerate(data['videos'],1):
        if not valid_id(v['id']): continue
        id = v['id']; title = escape(v['title'],quote=True)
        cards.append(f'''<article class="video-card"><div class="video-image"><iframe id="youtube-{id}" name="youtube-{id}" src="https://www.youtube-nocookie.com/embed/{id}?rel=0&amp;playsinline=1" title="{title}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"></iframe></div><div class="video-text"><span class="rank">{rank:02}</span><div><h3><a href="https://www.youtube.com/watch?v={id}" target="_blank" rel="noopener noreferrer">{title}</a></h3><p>{num(v['views'])} visualizações</p></div></div></article>''')
    if cards:
        html, replaced = re.subn(r'<!-- VIDEO_GRID_START -->.*?<!-- VIDEO_GRID_END -->', lambda m: '<!-- VIDEO_GRID_START -->\n'+f'<div class="video-grid" data-api-expires="{expiration}">'+''.join(cards)+'</div>\n<!-- VIDEO_GRID_END -->', html, count=1, flags=re.S)
        if replaced != 1:
            raise RuntimeError('Marcadores do ranking ausentes: atualize index.html junto com scripts/build.py.')
    live = data.get('live')
    if valid_id(live):
        expires = (now+timedelta(minutes=40)).isoformat()
        html = html.replace('<!-- LIVE_STATUS -->',f'<a class="live-link" data-api-expires="{expires}" href="https://www.youtube.com/watch?v={live}" target="_blank" rel="noopener noreferrer"><span class="live-dot" aria-hidden="true"></span> Ao vivo · Assistir agora</a>')
    return html

def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for filename in ('index.html','404.html','styles.css','script.js','privacidade.html','configurar-url.py'):
        shutil.copy2(ROOT/filename, OUT/filename)
    (OUT/'.nojekyll').touch()
    shutil.copytree(ROOT/'assets',OUT/'assets')
    base = os.environ.get('SITE_URL','')
    if base: subprocess.run([sys.executable,str(OUT/'configurar-url.py'),base],check=True)
    (OUT/'configurar-url.py').unlink()
    try:
        data = retrieve()
    except (RuntimeError, KeyError, TypeError, ValueError) as e:
        print('::warning::' + (str(e) if isinstance(e,RuntimeError) else 'Resposta inesperada da API.') + ' Publicando a versão estática de reserva.')
        data = None
    p = OUT/'index.html'
    p.write_text(render(p.read_text(),data,datetime.now(timezone.utc)),encoding='utf-8')
    print('Site preparado. Dados do YouTube:', 'atualizados' if data else 'reserva estática')

if __name__ == '__main__': main()
