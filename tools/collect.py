"""Collect every official highlight video per played fixture into fixtures[].vids.
Usage: python3 -I collect.py data.json [sport,...]   (writes data.json in place)
Each entry: {"id", "src", "len" (seconds), "lang" ("es" when Spanish)}. fixtures[].vid stays the default pick."""
import sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yt import search, secs
import find as F
import datetime
from yt import post
TODAY = datetime.date.today()

def ago_days(a):
    a = a.lower()
    if 'hour' in a or 'minute' in a: return 0
    m = re.search(r'(\d+) (day|week|month)', a)
    if not m: return None
    return int(m.group(1)) * {'day': 1, 'week': 7, 'month': 30}[m.group(2)]

MONTHS = ['january','february','march','april','may','june','july','august','september','october','november','december']
def date_ok(v, f):
    m = re.search(r'(' + '|'.join(MONTHS) + r') (\d{1,2}),? (20\d\d)', v['title'].lower())
    if not m: return True
    return f"{m.group(3)}-{MONTHS.index(m.group(1)) + 1:02d}-{int(m.group(2)):02d}" == f['date']

def in_window(v, f):
    if not date_ok(v, f): return False
    n = ago_days(v['ago']); since = (TODAY - datetime.date.fromisoformat(f['date'])).days
    if n is None: return False
    slack = 6 if n >= 14 else 0
    return since - 1 - slack <= n <= since + 4 + slack
  # reuse name matching; find.py only runs its loop when executed directly

DATA = sys.argv[1]
ONLY = sys.argv[2].split(',') if len(sys.argv) > 2 else None
d = json.load(open(DATA))

SPANISH = {'ESPN Deportes', 'Telemundo Deportes', 'TUDN USA'}
BAD = ['u19', 'u21', 'u18', 'academy', 'women', 'classic', 'full show', 'react', 'preview', 'analy', 'press conference',
       'interview', 'match cam', 'live', 'watchalong', 'tactical', 'breakdown', 'reaction', 'podcast', 'all goals', 'mic', 'presser']
OFFICIAL = {
    'laliga': {'Premier Sports', 'ESPN FC', 'ESPN Deportes', 'LALIGA EA SPORTS'},
    'nba': {'NBA', 'Gametime Highlights', 'GAMETIME HIGHLIGHTS'},
    'epl': {'Sky Sports Premier League', 'NBC Sports', 'Premier League', 'Telemundo Deportes'},
    'ucl': {'CBS Sports Golazo', 'TNT Sports', 'TUDN USA'},
}
NICE = {'GAMETIME HIGHLIGHTS': 'Gametime Highlights', 'Man City': 'Man City', 'Official Brighton & Hove Albion FC': 'Brighton'}

def queries(f):
    h, a = f['home'], f['away']
    return {'laliga': [f'{h} vs {a} LALIGA highlights', f'{h} {a} resumen ESPN Deportes'],
            'nba': [f'{h} vs {a} Full Game Highlights'],
            'epl': [f'{h} {a} extended highlights', f'{h} v. {a} PREMIER LEAGUE HIGHLIGHTS'],
            'ucl': [f'{h} vs. {a}: Extended Highlights', f'{h} {a} Champions League highlights']}[f['sport']]

def ok(v, f):
    t = v['title'].lower(); ch = v['ch']; s = secs(v['len'])
    if not v['len'] or s < 90 or s > 40 * 60 or any(b in t for b in BAD): return False
    if not (in_window(v, f) and F.has(v['title'], f['home']) and F.has(v['title'], f['away'])): return False
    sp = f['sport']
    club = 'fan' not in ch.lower() and (F.club_channel(ch, f['home']) or F.club_channel(ch, f['away']))
    if sp == 'nba': return ch in OFFICIAL['nba'] and 'full game' in t
    if ch == 'ESPN Deportes': return 540 <= s <= 1500
    if ch in OFFICIAL[sp]: return 'highlight' in t or 'resumen' in t
    if club and sp in ('epl', 'ucl', 'laliga'): return 'highlight' in t or 'resumen' in t
    return False

for f in d['fixtures']:
    F.d_sport = f['sport']
    if f['state'] != 'done' or (ONLY and f['sport'] not in ONLY): continue
    seen, out = set(), []
    for q in queries(f):
        for v in search(q):
            if v['id'] in seen: continue
            seen.add(v['id'])
            if v['id'] == f.get('vid') or ok(v, f):
                e = {'id': v['id'], 'src': NICE.get(v['ch'], v['ch']), 'len': secs(v['len'])}
                if v['ch'] in SPANISH: e['lang'] = 'es'
                out.append(e)
    if f.get('vid') and f['vid'] not in seen:
        hit = [v for v in search(f['vid']) if v['id'] == f['vid']]
        v = hit[0] if hit else {'ch': '', 'len': ''}
        out.append({'id': f['vid'], 'src': NICE.get(v['ch'], v['ch']), 'len': secs(v['len'])})
    if not f.get('vid') and out:
        f['vid'] = max(out, key=lambda e: e['len'])['id']
    out.sort(key=lambda e: (e['id'] != f.get('vid'), -e['len']))
    f['vids'] = out
    print(f['id'], [(e['src'], e['len'] // 60, e.get('lang', '')) for e in out], flush=True)
json.dump(d, open(DATA, 'w'), ensure_ascii=False, indent=1)
