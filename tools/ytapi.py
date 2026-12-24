"""YouTube Data API v3 helpers. Key comes from env YOUTUBE_API_KEY (never print or log it)."""
import os, json, re, urllib.request, urllib.error, urllib.parse
KEYS = [k for k in (os.environ.get('YOUTUBE_API_KEY', ''), os.environ.get('YOUTUBE_API_KEY_2', '')) if k]  # the second key is a spare for when the first runs out
KEY = KEYS[0] if KEYS else ''
UNITS = 0       # quota units this process has spent (list and videos calls cost 1 each); printed as a count only
_ki = 0         # index of the key in use
RUN_CAP = int(os.environ.get('YT_RUN_CAP', '700'))  # most quota units one run may spend; a full run normally needs about 250, so a runaway loop stops here
QUOTA_EXIT = 3  # exit code meaning "every key is out of quota until 08:00 UK"

def api(path, **p):
    global UNITS, _ki
    while True:
        if UNITS >= RUN_CAP: print('run quota cap reached; stopping YouTube calls for this run'); raise SystemExit(QUOTA_EXIT)
        p['key'] = KEYS[_ki] if KEYS else ''
        url = 'https://www.googleapis.com/youtube/v3/' + path + '?' + urllib.parse.urlencode(p)
        UNITS += 1
        try:
            return json.load(urllib.request.urlopen(url, timeout=30))
        except urllib.error.HTTPError as e:
            body = ''
            try: body = e.read().decode('utf-8', 'ignore')
            except Exception: pass
            if e.code == 403 and 'quotaExceeded' in body:
                if _ki + 1 < len(KEYS): _ki += 1; print('first key out of quota, using the spare key'); continue
                print('YouTube quota used up on every key; it resets at 08:00 UK')
                raise SystemExit(QUOTA_EXIT)
            raise SystemExit(f'API error {e.code} on {path}')  # message omitted: URL holds the key

def playlist_ids(pid, limit=400):
    out, tok = [], None
    while len(out) < limit:
        p = dict(part='contentDetails', maxResults=50, playlistId=pid)
        if tok: p['pageToken'] = tok
        d = api('playlistItems', **p)
        out += [i['contentDetails']['videoId'] for i in d.get('items', [])]
        tok = d.get('nextPageToken')
        if not tok: break
    return out

def iso_secs(s):
    m = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', s or '')
    d, h, mi, se = [int(x or 0) for x in m.groups()] if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + se

def details(ids):
    """Returns {id: {title, ch, pub, len, embeddable, allowed, blocked, privacy}}. Titles are for private matching only."""
    out = {}
    for i in range(0, len(ids), 50):
        d = api('videos', part='snippet,contentDetails,status', id=','.join(ids[i:i + 50]))
        for v in d.get('items', []):
            rr = v['contentDetails'].get('regionRestriction', {})
            out[v['id']] = dict(id=v['id'], title=v['snippet']['title'], ch=v['snippet']['channelTitle'], chid=v['snippet']['channelId'],
                                pub=v['snippet']['publishedAt'], len=iso_secs(v['contentDetails'].get('duration')),
                                embeddable=v['status'].get('embeddable', False), privacy=v['status']['privacyStatus'],
                                allowed=rr.get('allowed'), blocked=rr.get('blocked'),
                                live=v['snippet'].get('liveBroadcastContent', 'none'))
    return out

_short = {}
def is_short(vid, secs=None):
    """True for a YouTube Short (Kazim 24 Dec: Shorts are never a source). Shorts run up to 3 minutes, so length alone is not enough:
    youtube.com/shorts/ID answers 200 for a Short and redirects (303) to the normal watch page for any other video. Only videos of
    3 minutes or less are asked. A network error counts as not a Short, so a real highlight is never dropped by a bad connection."""
    if secs is not None and secs <= 60: return True
    if secs is not None and secs > 181: return False
    if vid not in _short:
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k): return None
        try:
            r = urllib.request.build_opener(NoRedirect).open(urllib.request.Request('https://www.youtube.com/shorts/' + vid, method='HEAD', headers={'User-Agent': 'Mozilla/5.0'}), timeout=20)
            _short[vid] = r.status == 200
        except urllib.error.HTTPError as e: _short[vid] = e.code == 200
        except Exception: _short[vid] = False
    return _short[vid]

def uk_ok(v):
    """What the API can prove: embeddable, public, not a Short, and not region-restricted away from GB."""
    if is_short(v.get('id', ''), v.get('len')): return False
    if not v['embeddable'] or v['privacy'] != 'public': return False
    if v['allowed'] is not None and 'GB' not in v['allowed']: return False
    if v['blocked'] and 'GB' in v['blocked']: return False
    return True

_emb = {}
def embed_ok(vid):
    """True when YouTube's own embed page says the video can play in an embedded player. The API's 'embeddable' flag is not enough:
    some owners (the NFL channel) allow it in the API but the player still answers Error 150. Unknown (network error) counts as not ok."""
    if vid not in _emb:
        try:
            req = urllib.request.Request('https://www.youtube-nocookie.com/embed/' + vid, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://kazim11.github.io/'})
            page = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')
            _emb[vid] = 'playableInEmbed' in page and 'PlayabilityStatus\\":{\\"status\\":\\"OK' in page
        except Exception:
            _emb[vid] = False
    return _emb[vid]

def region_ok(v):
    """Public and not region-restricted away from GB. Like uk_ok, but ignores the embeddable flag (used for external YouTube links)."""
    if v['privacy'] != 'public': return False
    if v['allowed'] is not None and 'GB' not in v['allowed']: return False
    return not (v['blocked'] and 'GB' in v['blocked'])
