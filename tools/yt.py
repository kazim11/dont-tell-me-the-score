import json, urllib.request
CTX = {"client": {"clientName": "WEB", "clientVersion": "2.20241201.00.00", "hl": "en", "gl": "GB"}}

def post(ep, body):
    body = {"context": CTX, **body}
    r = urllib.request.Request(f"https://youtubei.googleapis.com/youtubei/v1/{ep}?prettyPrint=false",
                               data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=30))

def walk(o, key):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key: yield v
            yield from walk(v, key)
    elif isinstance(o, list):
        for v in o: yield from walk(v, key)

def txt(x):
    if not x: return ''
    if 'simpleText' in x: return x['simpleText']
    return ''.join(r.get('text', '') for r in x.get('runs', []))

def vids(j):
    out = []
    for v in walk(j, 'videoRenderer'):
        out.append(dict(id=v['videoId'], title=txt(v.get('title')), len=txt(v.get('lengthText')),
                        ago=txt(v.get('publishedTimeText')), ch=txt(v.get('ownerText') or v.get('longBylineText'))))
    for v in walk(j, 'lockupViewModel'):
        if v.get('contentType') not in (None, 'LOCKUP_CONTENT_TYPE_VIDEO'): continue
        md = v.get('metadata', {}).get('lockupMetadataViewModel', {})
        title = md.get('title', {}).get('content', '')
        badges = [b['thumbnailBadgeViewModel'].get('text', '') for b in walk(v, 'badges') for b in b if 'thumbnailBadgeViewModel' in b]
        parts = [p.get('text', {}).get('content', '') for p in walk(md, 'metadataParts') for p in p]
        out.append(dict(id=v.get('contentId'), title=title, len=badges[0] if badges else '', ago=' / '.join(parts), ch=''))
    return out

def channel(cid, pages=1):
    j = post('browse', {"browseId": cid, "params": "EgZ2aWRlb3PyBgQKAjoA"})
    out = vids(j)
    for _ in range(pages - 1):
        c = list(walk(j, 'continuationCommand'))
        if not c: break
        j = post('browse', {"continuation": c[-1]['token']})
        out += vids(j)
    return out

def search(q):
    return vids(post('search', {"query": q}))

def secs(l):
    s = 0
    for x in (l.split(':') if l else ['0']): s = s * 60 + int(x)
    return s

def _uk_blocked():
    import os
    try: return set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uk_blocked.json'))))
    except Exception: return set()

def embeddable(vid):
    """True if the owner allows playing outside YouTube (oembed returns 200) and the video is not
    in uk_blocked.json (IDs that failed on a real UK device, from app/uk-check.html)."""
    import urllib.error
    if vid in _uk_blocked(): return False
    try:
        urllib.request.urlopen(f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={vid}", timeout=20)
        return True
    except urllib.error.HTTPError:
        return False
