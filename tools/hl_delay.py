"""Measures, per league, how long after full time the first highlight video is posted, and stores the medians in data.json
under "hl" so the app can show "highlights usually appear around HH:MM". Usage: python3 -I tools/hl_delay.py data.json [--write]
Cost: videos.list part=snippet, 1 quota unit per 50 videos, and only for finished games not measured before (kept in hl.games).
Full time = kick-off + game length (football 115 min, NBA 155, NFL 200). A game's delay uses its earliest-posted linked video.
Prints counts and minutes only: never titles, teams or results. Needs env YOUTUBE_API_KEY."""
import sys, os, json, statistics, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytapi
GL = {'epl': 115, 'laliga': 115, 'ucl': 115, 'nba': 155, 'nfl': 200}
MINN = 8; HOLD = 60  # fewer than MINN measured games: hold the league at a one hour estimate (flagged est) until enough are measured
MAXD = 72 * 60  # a delay over 3 days means a late or mistaken link, not the channel's normal speed

def feeds():
    """Free (no quota) upload times from each source channel's public RSS feed: its newest ~15 videos. Titles are used only for
    matching NFL games in memory and are never stored or printed. A feed that cannot be read is skipped."""
    src = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sources.json'))); out = []
    ns = {'a': 'http://www.w3.org/2005/Atom', 'y': 'http://www.youtube.com/xml/schemas/2015'}
    for sp in GL:
        for cid in src.get(sp, {}).get('ids', []) + src.get(sp, {}).get('extra_ids', []):
            try:
                x = ET.fromstring(urllib.request.urlopen(urllib.request.Request('https://www.youtube.com/feeds/videos.xml?channel_id=' + cid, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read())
            except Exception: continue
            for e in x.findall('a:entry', ns):
                out.append((e.find('y:videoId', ns).text, e.find('a:published', ns).text, (e.find('a:title', ns).text or '').lower(), sp))
    return out
data = os.path.abspath(sys.argv[1]); WRITE = '--write' in sys.argv
d = json.load(open(data)); hl = d.setdefault('hl', {}); games = hl.setdefault('games', {})
P = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
todo = [f for f in d['fixtures'] if f['state'] == 'done' and f.get('ko') and f.get('vids') and f['id'] not in games and f['sport'] in GL]
pub = json.load(open(sys.argv[sys.argv.index('--pub') + 1])) if '--pub' in sys.argv else {}  # optional upload times read from RSS feeds
FEEDS = feeds() if '--feeds' in sys.argv else []
for i, p_, _, _ in FEEDS: pub.setdefault(i, p_)
ids = sorted({v['id'] for f in todo for v in f['vids']} - set(pub))
if '--no-api' in sys.argv: ids = []
for i in range(0, len(ids), 50):
    for it in ytapi.api('videos', part='snippet', id=','.join(ids[i:i + 50])).get('items', []): pub[it['id']] = it['snippet']['publishedAt']
for f in todo:
    ts = [(P(pub[v['id']]), v.get('src', '?')) for v in f['vids'] if v['id'] in pub]
    if not ts: continue
    t, src = min(ts); games[f['id']] = [round((t - P(f['ko']) - GL[f['sport']] * 60) / 60), src]
for f in d['fixtures']:  # NFL games carry no linked video, so match the official channel's feed by team names (titles never kept)
    if f['sport'] != 'nfl' or f['state'] != 'done' or not f.get('ko') or f['id'] in games: continue
    k = P(f['ko']); nick = [t.split()[-1].lower() for t in (f['home'], f['away'])]
    m = [P(p_) for _, p_, t, sp in FEEDS if sp == 'nfl' and 'highlight' in t and all(n in t for n in nick) and k < P(p_) < k + 72 * 3600]
    if m: games[f['id']] = [round((min(m) - k - GL['nfl'] * 60) / 60), 'NFL']
print('measured', len(todo), 'new games,', len(ids), 'videos, units', ytapi.UNITS)
byid = {f['id']: f for f in d['fixtures']}
for sp in GL:
    a = [(m, s) for g, (m, s) in games.items() if g in byid and byid[g]['sport'] == sp and -60 <= m <= MAXD]
    if sp == 'laliga': a = [x for x in a if x[1] == 'Premier Sports']  # La Liga timing uses Premier Sports alone (club channels skew it)
    if not a: hl[sp] = {'min': HOLD, 'n': 0, 'est': True}; continue
    m = sorted(x for x, _ in a); q = lambda p: m[min(len(m) - 1, int(p * len(m)))]
    srcs = {}
    for x, s in a: srcs.setdefault(s, []).append(x)
    hl[sp] = {'min': round(statistics.median(m)), 'p25': q(.25), 'p75': q(.75), 'n': len(m),
              'src': {s: {'min': round(statistics.median(v)), 'n': len(v)} for s, v in srcs.items()}}
    if len(m) < MINN: hl[sp].update(est=True, med=hl[sp]['min'], min=HOLD)  # med keeps the thin measured median for reference
    print(sp, 'n', len(m), 'median', hl[sp].get('med', hl[sp]['min']), 'min; middle half', q(.25), 'to', q(.75), '; by source', {s: (round(statistics.median(v)), len(v)) for s, v in srcs.items()})
hl['games'] = {g: v for g, v in games.items() if g in byid}
if WRITE: json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1)
