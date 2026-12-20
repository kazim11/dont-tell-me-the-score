"""Audit, counts only (safe for the public log): (1) every fixture's home and away against ESPN's scoreboard, (2) played games from the last 14 days
with no video, and why (a candidate over the length cap, outside the date window, or none in the feed). Never prints teams, titles or results.
Usage: python3 -I audit.py data.json   (needs env YOUTUBE_API_KEY for part 2).  Exit code 0 always; a summary line is added to the Actions summary."""
import sys, os, json, datetime, collections, re, urllib.request
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
P = {'epl': 'soccer/eng.1', 'laliga': 'soccer/esp.1', 'ucl': 'soccer/uefa.champions', 'nba': 'basketball/nba', 'nfl': 'football/nfl'}
def get(u): return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))
d = json.load(open(sys.argv[1])); today = datetime.date.today(); lines = []
# 1. home / away order against ESPN (fixtures within 30 days either side)
cache = {}; res = collections.Counter()
for f in d['fixtures']:
    base = datetime.date.fromisoformat(f['date'])
    if abs((base - today).days) > 30 or f['sport'] not in P: continue
    evs = []
    for off in (-1, 0, 1):
        k = (f['sport'], (base + datetime.timedelta(days=off)).isoformat())
        if k not in cache:
            try: cache[k] = get(f"https://site.api.espn.com/apis/site/v2/sports/{P[k[0]]}/scoreboard?dates={k[1].replace('-', '')}&limit=300").get('events', [])
            except Exception: cache[k] = []
        evs += cache[k]
    st = 'not found'
    for e in evs:
        c = e['competitions'][0]['competitors']; h = next((x for x in c if x['homeAway'] == 'home'), None); a = next((x for x in c if x['homeAway'] == 'away'), None)
        if not h or not a: continue
        if (h['team']['displayName'], a['team']['displayName']) == (f['home'], f['away']): st = 'ok'; break
        if (h['team']['displayName'], a['team']['displayName']) == (f['away'], f['home']): st = 'SWAPPED'; break
    res[st] += 1
lines.append('home/away vs ESPN: ' + ', '.join(f'{k} {v}' for k, v in sorted(res.items())))
# 2. played games without a video, and why
try:
    import collect_api as C, find as F
    from ytapi import uk_ok
    F.learn_espn_names(); pools = {}; why = collections.Counter()
    for f in d['fixtures']:
        if f['state'] != 'done' or f.get('vid') or f.get('ext') or f['sport'] not in C.SRC or (today - datetime.date.fromisoformat(f['date'])).days > 14: continue
        pools.setdefault(f['sport'], C.load_pool(f['sport'], 200)); F.d_sport = f['sport']; r = set()
        for i, v in pools[f['sport']].items():
            if not (F.has(v['title'], f['home']) and F.has(v['title'], f['away'])) or 'full game' in v['title'].lower(): continue
            d0 = datetime.date.fromisoformat(f['date']); pub = datetime.date.fromisoformat(v['pub'][:10])
            if v['len'] > C.MAX_LEN: r.add('over the length cap')
            elif not (d0 <= pub <= d0 + datetime.timedelta(days=10)): r.add('outside the date window')
            elif not uk_ok(v): r.add('not playable in the UK')
        for x in (sorted(r) or ['no candidate in the feed']): why[(f['sport'], x)] += 1
    lines.append('games with no video (last 14 days): ' + ('none' if not why else ', '.join(f'{s}: {n} {w}' for (s, w), n in sorted(why.items()))))
except SystemExit as e:
    lines.append('video audit skipped: ' + str(e)[:60])
for l in lines: print(l)
if os.environ.get('GITHUB_STEP_SUMMARY'):
    open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('\n'.join(lines) + '\n')
