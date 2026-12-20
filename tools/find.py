import sys, json, re, unicodedata
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yt import search, secs, embeddable

d_sport = ''

def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9 ]', ' ', s)

GENERIC = {'fc', 'cf', 'city', 'united', 'club', 'real', 'athletic', 'hotspur', 'the', 'and', 'hove', 'albion',
           'town', 'afc', 'cp', 'sk', 'vfb', 'rb', 'psv', 'as', 'aek', 'de', 'los', 'angeles', 'new', 'golden', 'state'}
ALIAS = {'Manchester City': ['man city', 'manchester city'], 'Manchester United': ['man utd', 'man united', 'manchester united'],
         'Paris Saint-Germain': ['psg', 'paris'], 'Internazionale': ['inter'], 'Bayern Munich': ['bayern'],
         'Atlético Madrid': ['atletico', 'atleti'], 'Barcelona': ['barcelona', 'barca'], 'Borussia Dortmund': ['dortmund', 'bvb'],
         'Bodo/Glimt': ['bodo', 'glimt'], 'Nottingham Forest': ['forest', 'nottingham'], 'Tottenham Hotspur': ['tottenham', 'spurs'],
         'Brighton & Hove Albion': ['brighton'], 'AFC Bournemouth': ['bournemouth', 'b mouth', 'bmouth'], 'Real Madrid': ['real madrid'],
         'Real Betis': ['betis'], 'Racing Santander': ['racing'], 'Rayo Vallecano': ['rayo'], 'Celta Vigo': ['celta'],
         'AS Roma': ['roma'], 'Sporting CP': ['sporting'], 'RB Leipzig': ['leipzig'], 'PSV Eindhoven': ['psv'],
         'VfB Stuttgart': ['stuttgart'], 'FC Porto': ['porto'], 'LASK Linz': ['lask'], 'Viking FK': ['viking'],
         'Feyenoord Rotterdam': ['feyenoord'], 'Sabah FK': ['sabah'], 'AEK Athens': ['aek'], 'Club Brugge': ['brugge', 'bruges'],
         'Slavia Prague': ['slavia'], 'Slovan Bratislava': ['slovan'], 'Shakhtar Donetsk': ['shakhtar'], 'Ipswich Town': ['ipswich'],
         'Newcastle United': ['newcastle'], 'Leeds United': ['leeds'], 'Coventry City': ['coventry'], 'Hull City': ['hull'],
         'Aston Villa': ['aston villa', 'villa'], 'Crystal Palace': ['palace']}

EXTRA = {}  # spellings learned from ESPN (short name, nickname, location), filled by learn_espn_names()

def learn_espn_names():
    """Add every club's own short name and nickname from ESPN to the matcher. Failure is harmless: the fixed ALIAS list still works."""
    import urllib.request
    for code in ('eng.1', 'esp.1', 'uefa.champions'):
        try:
            req = urllib.request.Request(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/teams?limit=100', headers={'User-Agent': 'Mozilla/5.0'})
            teams = json.load(urllib.request.urlopen(req, timeout=30))['sports'][0]['leagues'][0]['teams']
        except Exception:
            continue
        for t in teams:
            t = t['team']; names = []
            for k in ('shortDisplayName', 'nickname', 'name', 'location'):
                n = norm(t.get(k) or '').strip()
                if len(n) >= 4 and n not in GENERIC and n not in names: names.append(n)
            EXTRA.setdefault(t['displayName'], []).extend(n for n in names if n not in EXTRA.get(t['displayName'], []))
    return sum(len(v) for v in EXTRA.values())

def keys(team):
    if team in ALIAS: return ALIAS[team] + [k for k in EXTRA.get(team, []) if k not in ALIAS[team]]
    toks = [t for t in norm(team).split() if t not in GENERIC and len(t) > 2]
    base = toks[-1:] if d_sport in ('nba', 'nfl') else toks
    return base + ([] if d_sport in ('nba', 'nfl') else [k for k in EXTRA.get(team, []) if k not in base])

def has(text, team):
    t = ' ' + norm(text) + ' '
    return any(' ' + k + ' ' in t or (len(k) > 4 and k in t) for k in keys(team))

def recent(ago, maxdays=14):
    a = ago.lower()
    if 'hour' in a or 'minute' in a: return True
    m = re.search(r'(\d+) (day|week)', a)
    if not m: return False
    n = int(m.group(1)) * (7 if m.group(2) == 'week' else 1)
    return n <= maxdays

def club_channel(ch, team):
    c = norm(ch)
    if any(b in c for b in ['inside', 'fan', 'news', 'sky', 'nbc', 'espn', 'tnt', 'cbs', 'telemundo', 'bein', 'dazn', 'premier league']): return False
    return has(ch, team)

if __name__ == '__main__':
    DATA = sys.argv[1]
    ONLY = sys.argv[2].split(',') if len(sys.argv) > 2 else None
    d = json.load(open(DATA))
    res = {}
    for f in d['fixtures']:
        d_sport = f['sport']
        if f['state'] != 'done' or f.get('vid'): continue
        if ONLY and d_sport not in ONLY: continue
        h, a = f['home'], f['away']
        if d_sport == 'laliga':
            qs = [f'{h} vs {a} LALIGA highlights']
            tiers = [lambda v: v['ch'] == 'Premier Sports' and 'highlights' in v['title'].lower(), lambda v: v['ch'] == 'ESPN FC' and 'laliga highlights' in v['title'].lower(), lambda v: v['ch'] == 'ESPN Deportes']
        elif d_sport == 'nba':
            qs = [f'{h} vs {a} Full Game Highlights']
            tiers = [lambda v: v['ch'] == 'NBA' and 'full game' in v['title'].lower(),
                     lambda v: v['ch'] == 'Gametime Highlights' and 'full game' in v['title'].lower()]
        elif d_sport == 'epl':
            qs = [f'{h} {a} extended highlights', f'{h} v {a} Sky Sports Premier League highlights', f'{h} v. {a} PREMIER LEAGUE HIGHLIGHTS NBC Sports']
            tiers = [lambda v: 'extended' in v['title'].lower() and secs(v['len']) >= 420 and (club_channel(v['ch'], h) or club_channel(v['ch'], a)),
                     lambda v: v['ch'] == 'Sky Sports Premier League' and 'highlights' in v['title'].lower(),
                     lambda v: v['ch'] == 'NBC Sports' and 'premier league highlights' in v['title'].lower()]
        else:
            qs = [f'{h} vs. {a}: Extended Highlights CBS Sports Golazo', f'{h} vs {a} Champions League highlights TNT Sports']
            tiers = [lambda v: v['ch'] in ('CBS Sports Golazo', 'TNT Sports') and 'extended highlights' in v['title'].lower()]
        seen, cands = set(), []
        for q in qs:
            for v in search(q):
                if v['id'] in seen: continue
                seen.add(v['id'])
                if recent(v['ago']) and has(v['title'], h) and has(v['title'], a) and v['len']:
                    if embeddable(v['id']): cands.append(v)
        pick = None
        for i, t in enumerate(tiers if d_sport != 'epl' else []):
            tc = [v for v in cands if t(v)]
            long = [v for v in tc if secs(v['len']) >= 600]
            if long:
                pick = max(long, key=lambda v: secs(v['len'])); break
        if not pick:
            for t in tiers:
                tc = [v for v in cands if t(v)]
                if tc: pick = max(tc, key=lambda v: secs(v['len'])); break
        res[f['id']] = pick and {k: pick[k] for k in ('id', 'ch', 'len')}
        others = sorted({(v['ch'], v['len']) for v in cands}, key=lambda x: -secs(x[1]))[:5]
        print(f['id'], '->', pick and (pick['ch'], pick['len'], pick['id']), '| other:', others, flush=True)
    json.dump(res, open('/tmp/picks-' + '-'.join(ONLY or ['all']) + '.json', 'w'), indent=1)
