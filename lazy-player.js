/* Lightweight YouTube facade. The API-generated ranking remains the source of truth. */
(() => {
  'use strict';
  const source = document.getElementById('video-ranking-source');
  const mount = document.getElementById('video-ranking-mount');
  if (!source || !mount) return;
  const content = source.content.cloneNode(true);
  for (const frame of content.querySelectorAll('.video-image iframe')) {
    const url = new URL(frame.getAttribute('src'), document.baseURI);
    const match = /^\/embed\/([A-Za-z0-9_-]{11})$/.exec(url.pathname);
    if (!match || !['www.youtube-nocookie.com', 'www.youtube.com'].includes(url.hostname)) continue;
    const id = match[1];
    const title = frame.title || 'Vídeo do YouTube';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'youtube-facade';
    button.setAttribute('aria-label', 'Reproduzir: ' + title);
    const thumbnail = document.createElement('img');
    thumbnail.alt = '';
    thumbnail.decoding = 'async';
    thumbnail.loading = 'lazy';
    thumbnail.width = 1280;
    thumbnail.height = 720;
    thumbnail.referrerPolicy = 'strict-origin-when-cross-origin';
    const resolutions = [['maxresdefault', 640], ['sddefault', 480], ['hqdefault', 320], ['mqdefault', 240]];
    let attempt = 0;
    function loadThumbnail() {
      if (attempt >= resolutions.length) { thumbnail.hidden = true; return; }
      thumbnail.src = 'https://i.ytimg.com/vi/' + id + '/' + resolutions[attempt][0] + '.jpg';
    }
    function nextThumbnail() { attempt++; loadThumbnail(); }
    thumbnail.addEventListener('error', nextThumbnail);
    thumbnail.addEventListener('load', () => {
      // Missing maxres images sometimes return a small placeholder with HTTP 200.
      if (attempt < resolutions.length && thumbnail.naturalWidth < resolutions[attempt][1]) nextThumbnail();
    });
    const badge = document.createElement('span');
    badge.className = 'youtube-play-badge';
    badge.setAttribute('aria-hidden', 'true');
    badge.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24" focusable="false"><path fill="currentColor" d="M8 4.5v15l12-7.5z"/></svg>';
    button.append(thumbnail, badge);
    frame.replaceWith(button);
    loadThumbnail();
    button.addEventListener('click', () => {
      url.searchParams.set('autoplay', '1');
      url.searchParams.set('playsinline', '1');
      frame.src = url.href;
      frame.loading = 'eager';
      frame.referrerPolicy = 'strict-origin-when-cross-origin';
      frame.setAttribute('allowfullscreen', '');
      button.replaceWith(frame);
      frame.focus({preventScroll:true});
    }, {once:true});
  }
  mount.replaceWith(content);
  source.remove();
})();
