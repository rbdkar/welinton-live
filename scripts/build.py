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
        # Do not print URL, response body or credentials.
        raise RuntimeError(f'YouTube API: {resource}, HTTP {e.code}. Confira a chave, API e cotas.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f'YouTube API: não foi possível consultar {resource}.') from None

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
        for v in api('videos', part='snippet,statistics,status', id=','.join(ids[start:start+50])).get('items', []):
            s = v.get('status', {})
            if s.get('privacyStatus') == 'public' and s.get('embeddable') and v.get('snippet',{}).get('liveBroadcastContent') not in ('live','upcoming') and 'viewCount' in v.get('statistics',{}):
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

def num(value): return f'{int(value):,}'.replace(',','.')
def valid_id(v): return isinstance(v,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',v))

def render(html, data, now):
    if not data: return html
    date = now.strftime('%d/%m/%Y %H:%M UTC')
    expiration = (now + timedelta(days=29)).isoformat()
    stamp = escape(date)
    sub = data['subscribers']
    summary = f'<strong>{num(data["views"])}</strong> visualizações do canal'
    if sub is not None: summary += f' <span>·</span> <strong>{num(sub)}</strong> inscritos'
    summary += f' <span>·</span> <strong>{num(data["videoCount"])}</strong> vídeos'
    metrics = f'<p class="yt-current" data-api-expires="{expiration}"><b>YouTube</b> · {summary}<small>Atualizado em {stamp} · Fonte: YouTube Data API</small></p>'
    html = html.replace('<!-- YOUTUBE_STATS -->', metrics)
    cards = []
    for rank,v in enumerate(data['videos'],1):
        if not valid_id(v['id']): continue
        id = v['id']; title = escape(v['title'],quote=True)
        cards.append(f'''<article class="video-card"><div class="video-image"><iframe src="https://www.youtube-nocookie.com/embed/{id}?rel=0&amp;playsinline=1" title="{title}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen"></iframe></div><div class="video-text"><span class="rank">{rank:02}</span><div><h3><a href="https://www.youtube.com/watch?v={id}" target="_blank" rel="noopener noreferrer">{title}</a></h3><p>{num(v['views'])} visualizações</p></div></div></article>''')
    if cards:
        html = re.sub(r'<div class="video-grid">.*?</article></div>',lambda m: f'<div class="video-grid" data-api-expires="{expiration}">'+''.join(cards)+'</div>',html,count=1,flags=re.S)
        html = html.replace('Os vídeos mais assistidos do canal</h2>','Os vídeos mais assistidos do canal</h2>')
        html = html.replace('<!-- YOUTUBE_RANK_NOTE -->',f'<p class="yt-rank-note" data-api-expires="{expiration}">Vídeos públicos incorporáveis, incluindo Shorts. Fonte: YouTube Data API · {stamp}</p>')
    live = data.get('live')
    if valid_id(live):
        expires = (now+timedelta(minutes=40)).isoformat()
        html = html.replace('<!-- LIVE_STATUS -->',f'<a class="live-link" data-api-expires="{expires}" href="https://www.youtube.com/watch?v={live}" target="_blank" rel="noopener noreferrer"><span class="live-dot" aria-hidden="true"></span> Ao vivo · Assistir agora</a>')
    return html

def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for filename in ('index.html','404.html','styles.css','script.js','privacidade.html','.nojekyll','configurar-url.py'):
        shutil.copy2(ROOT/filename, OUT/filename)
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
