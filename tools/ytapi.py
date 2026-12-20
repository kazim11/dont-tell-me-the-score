"""YouTube Data API v3 helpers. Key comes from env YOUTUBE_API_KEY (never print or log it)."""
import os, json, re, urllib.request, urllib.parse
KEY = os.environ.get('YOUTUBE_API_KEY', '')

def api(path, **p):
    p['key'] = KEY
    url = 'https://www.googleapis.com/youtube/v3/' + path + '?' + urllib.parse.urlencode(p)
    try:
        return json.load(urllib.request.urlopen(url, timeout=30))
    except urllib.error.HTTPError as e:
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
            out[v['id']] = dict(title=v['snippet']['title'], ch=v['snippet']['channelTitle'], chid=v['snippet']['channelId'],
                                pub=v['snippet']['publishedAt'], len=iso_secs(v['contentDetails'].get('duration')),
                                embeddable=v['status'].get('embeddable', False), privacy=v['status']['privacyStatus'],
                                allowed=rr.get('allowed'), blocked=rr.get('blocked'),
                                live=v['snippet'].get('liveBroadcastContent', 'none'))
    return out

def uk_ok(v):
    """What the API can prove: embeddable, public, and not region-restricted away from GB."""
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
