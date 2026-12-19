"""BBC iPlayer Premier League group page as a second, link-only EPL source. Reads the page's own embedded data (UK content, public).
Only the programme id and release time are ever kept; BBC titles and descriptions are read in memory for matching and never
stored, printed or logged. Usage in code: bbc.fetch() -> list of episodes (private), bbc.match(ep, fixture) -> bool."""
import re, json, urllib.request, datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import find as F
URL = 'https://www.bbc.co.uk/iplayer/group/m002hrg6'
UA = 'Mozilla/5.0 (compatible; personal-highlights-checker)'

def fetch(url=URL):
    h = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30).read().decode('utf8', 'ignore')
    for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.S):
        s = m.group(1)
        if '__IPLAYER_REDUX_STATE__' in s:
            d = json.loads(s[s.index('{'):s.rindex('}') + 1]); break
    else:
        raise SystemExit('BBC page data not found')
    eps = []
    def find(o):
        if isinstance(o, dict):
            if o.get('type') == 'episode' and o.get('id'): eps.append(o)
            for v in o.values(): find(v)
        elif isinstance(o, list):
            for v in o: find(v)
    find(d)
    out = {}
    for e in eps:
        text = ' '.join(str(x) for x in (e.get('title'), e.get('subtitle'), e.get('editorial_title'), (e.get('synopses') or {}).get('small')) if x)
        out[e['id']] = {'id': e['id'], 'pub': e.get('release_date_time', ''), 'text': text}
    return list(out.values())

def match(ep, f):
    """Both clubs named in the programme text and released 0-3 days after the game's date."""
    if not ep['pub']: return False
    d0 = datetime.date.fromisoformat(f['date']); pub = datetime.date.fromisoformat(ep['pub'][:10])
    if not (d0 <= pub <= d0 + datetime.timedelta(days=3)): return False
    F.d_sport = f['sport']
    return F.has(ep['text'], f['home']) and F.has(ep['text'], f['away'])
