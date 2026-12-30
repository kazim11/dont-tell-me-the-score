"""Safety check before an automatic data commit. Usage: validate.py OLD.json NEW.json. Prints only pass or a short reason."""
import sys, json, re
old, new = (json.load(open(p)) for p in sys.argv[1:3])
bad = []
if set(old) - set(new) - {'preview', 'report'} or set(new) - set(old) - {'motd', 'motd_next', 'hl', 'preview', 'report'}: bad.append('top-level keys changed')
for x in new.get('motd', []):
    if not ({'url', 'len', 'date', 'expires'} <= set(x) <= {'url', 'len', 'date', 'expires', 'live', 'end'}) or not x['url'].startswith('https://www.bbc.co.uk/iplayer/episode/'): bad.append('bad Match of the Day entry')
for x in new.get('motd_next', []):
    if set(x) != {'date', 'start', 'ch'} or x['ch'] not in ('BBC One', 'BBC Two') or not re.fullmatch(r'\d{4}-\d\d-\d\d', x['date']) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\dZ', x['start']): bad.append('bad Match of the Day schedule entry')
PV = re.compile(r"\b(won|win|wins|winner|beat|beats|defeat|defeated|lost|loss|comeback|thriller|upset|final score|scored|goal|goals|form|unbeaten|streak|points)\b", re.I)
pv = new.get('preview', {})
if not isinstance(pv, dict): bad.append('bad preview')
else:
    for k, v in pv.items():
        if not re.fullmatch(r'[a-z0-9]+:\d+', k) or not isinstance(v, list) or not 1 <= len(v) <= 4 or any(not isinstance(x, str) or len(x) > 140 for x in v): bad.append('bad preview entry')
        elif any(PV.search(x) for x in v): bad.append('result wording in a preview')
oldf = {f['id']: f for f in old['fixtures']}; newf = {f['id']: f for f in new['fixtures']}
rp = new.get('report', {})
SIDE = {'n', 'pos', 'gp', 'gf', 'ga', 'ar', 'dr', 'vr'}
def okrow(x): return isinstance(x, dict) and set(x) == {'r', 'o', 's', 'v', 'd'} and x['r'] in 'WDL' and x['v'] in 'HA' and re.fullmatch(r'\d{1,3}-\d{1,3}', str(x['s'])) and re.fullmatch(r'\d{4}-\d\d-\d\d', str(x['d'])) and isinstance(x['o'], str) and len(x['o']) < 40
if not isinstance(rp, dict): bad.append('bad report')
else:
    ids = {f['id'] for f in new['fixtures']}
    for k, v in rp.items():
        txt = v.get('why', []) + v.get('stakes', []) + v.get('fx', []) + [v.get('rv', '')] if isinstance(v, dict) else []
        if k not in ids or not isinstance(v, dict) or not {'why', 'stakes', 'rv'} <= set(v) <= {'why', 'stakes', 'rv', 'fx', 'st', 'fm'} or not all(isinstance(x, str) and len(x) < 160 for x in txt) or len(v['why']) > 3 or len(v['stakes']) > 2: bad.append('bad report entry')
        elif any(PV.search(x) or re.search(r'\d+-\d+', x) for x in txt): bad.append('result wording in a report')
        elif 'st' in v and (set(v['st']) != {'h', 'a', 'n'} or any(set(v['st'][z]) != SIDE or not re.fullmatch(r'\d+-\d+(-\d+)?|', str(v['st'][z]['vr'])) for z in 'ha')): bad.append('bad report stats')
        elif 'fm' in v and (set(v['fm']) != {'h', 'a', 'm'} or not all(okrow(x) and x['d'] < newf[k]['ko'][:10] for z in v['fm'] for x in v['fm'][z])): bad.append('bad report form')  # form rows must be games played before this one
keys = set().union(*[set(f) for f in old['fixtures']]) | {'ext', 'big', 'tv', 'hype'}
if any(oldf[i]['state'] != 'pre' for i in set(oldf) - set(newf)): bad.append('a played game was removed')  # moved or cancelled upcoming games may go
if old.get('sports') != new.get('sports') or old.get('teams') != new.get('teams'): bad.append('sports or teams changed')
WORDS = re.compile(r"\b(won|win|wins|winner|beat|beats|defeat|defeated|lost|loss|comeback|thriller|upset|final score|scored|goal)\b", re.I)
for i, f in newf.items():
    for x in f.get('ext', []):
        if not re.fullmatch(r'https://www\.bbc\.co\.uk/iplayer/episode/\w+|https://www\.youtube\.com/watch\?v=[\w-]{11}', str(x.get('url', ''))) or not set(x) <= {'src', 'url', 'len'}: bad.append('bad external link')
    if any(x.get('len', 999) <= 60 for x in f.get('vids', [])): bad.append('a Short is linked')  # Shorts are never a source (Kazim, 24 Dec); updater also checks /shorts/ per video
    if set(f) - keys: bad.append('unknown field in a fixture')
    if 'tv' in f and not (isinstance(f['tv'], list) and f['tv'] and all(isinstance(x, str) and 0 < len(x) < 40 for x in f['tv'])): bad.append('bad tv field')
    if any(not set(x) <= {'id', 'src', 'len', 'pub', 'no'} or ('no' in x and not (isinstance(x['no'], list) and all(re.fullmatch(r'[A-Z]{2}', str(c)) for c in x['no']))) or ('pub' in x and not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', str(x['pub']))) for x in f.get('vids', [])): bad.append('bad video entry')
    if f['state'] not in ('pre', 'done', 'postponed'): bad.append('bad state')
    if 'big' in f and f['big'] != 1: bad.append('bad big mark')
    if 'hype' in f and not (isinstance(f['hype'], int) and 0 <= f['hype'] <= 100): bad.append('bad hype')
    o = oldf.get(i)
    if o is None or o.get('story') != f.get('story'):
        if WORDS.search(f.get('story', '')): bad.append('result wording in a story')
    if o and o['state'] == 'done' and f['state'] != 'done': bad.append('a finished game went back')
M = 'January February March April May June July August September October November December'.split()
for i, f in newf.items():  # a head-to-head line must not reach back to the game's own month: that meeting could be this game
    m = re.search(r'Most recent, ([A-Za-z]+) (\d{4})', f.get('story', ''))
    if m and m.group(1) in M and (int(m.group(2)), M.index(m.group(1)) + 1) >= (int(f['date'][:4]), int(f['date'][5:7])): bad.append('head-to-head may include this game')
print('FAIL: ' + '; '.join(sorted(set(bad))) if bad else 'ok'); sys.exit(1 if bad else 0)
