"""Configure as URLs públicas antes de publicar: python3 configurar-url.py https://usuario.github.io/repositorio/"""
import sys, re
from pathlib import Path
from urllib.parse import urlsplit
from html import escape
if len(sys.argv) != 2:
    raise SystemExit(__doc__)
url = sys.argv[1].rstrip('/') + '/'
u = urlsplit(url)
if u.scheme != 'https' or not u.netloc or u.query or u.fragment or u.username or u.password:
    raise SystemExit('Informe a URL HTTPS final do site, sem parâmetros.')
root = Path(__file__).resolve().parent
page = root / 'index.html'
s = page.read_text(encoding='utf-8')
s = re.sub(r'<link rel="canonical"[^>]*>\s*', '', s)
s = re.sub(r'<meta property="og:url"[^>]*>\s*', '', s)
s = re.sub(r'(<meta property="og:image" content=")[^"]*(")', lambda m: m[1]+escape(url+'assets/share-cover.jpg',quote=True)+m[2], s)
s = re.sub(r'(<meta name="twitter:image" content=")[^"]*(")', lambda m: m[1]+escape(url+'assets/share-cover.jpg',quote=True)+m[2], s)
s = s.replace('</head>', '<link rel="canonical" href="'+escape(url,quote=True)+'">\n<meta property="og:url" content="'+escape(url,quote=True)+'">\n</head>')
page.write_text(s, encoding='utf-8')
error = root / '404.html'
s = error.read_text(encoding='utf-8')
s = re.sub(r'(id="home" class="home" href=")[^"]*(")', lambda m:m[1]+escape(url,quote=True)+m[2], s)
error.write_text(s, encoding='utf-8')
print('URL pública configurada:', url)
