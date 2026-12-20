"""Add finished NBA games (US Eastern dates) with spoiler-free stories. Records are counted from the scoreboards
and used only to write 'before tip-off' records; results are never stored or printed.
Usage: python3 -I build_nba.py data.json FROM TO   (dates YYYY-MM-DD, inclusive)  then run collect_api.py and score.py."""
import sys, json, re, datetime, urllib.request, unicodedata
API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates="
def get(u): return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
def slug_of(t):
    for l in t.get("links", []):
        m = re.search(r"/_/(?:name/\w+/|id/\d+/)([a-z0-9-]+)$", l.get("href", ""))
        if m: return m.group(1)
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t["displayName"]).encode("ascii", "ignore").decode().lower()).strip("-")
data, a, b = sys.argv[1], datetime.date.fromisoformat(sys.argv[2]), datetime.date.fromisoformat(sys.argv[3])
d = json.load(open(data)); have = {f['id'] for f in d['fixtures']}
rec, met, out = {}, {}, []
day = datetime.date(2026, 10, 15)
while day <= b:
    for e in get(API + day.strftime('%Y%m%d'))['events']:
        if e['season']['type'] != 2 or e['status']['type']['name'] != 'STATUS_FINAL': continue
        c = e['competitions'][0]; h = [x for x in c['competitors'] if x['homeAway'] == 'home'][0]; w = [x for x in c['competitors'] if x['homeAway'] == 'away'][0]
        hn, wn = h['team']['displayName'], w['team']['displayName']
        if a <= day:
            r = lambda n: '%d-%d' % tuple(rec.get(n, (0, 0)))
            m = met.get(frozenset((hn, wn)), 0)
            tail = 'First meeting of the season.' if m == 0 else ('Second meeting of the season.' if m == 1 else f'Meeting number {m + 1} this season.')
            story = f"{wn} visit {hn}. Records before tip-off: {hn} {r(hn)} and {wn} {r(wn)}. Head-to-head: {tail}"
            fid = f"nba-{day.isoformat()}-{slug_of(h['team'])}"
            ex = next((f for f in d['fixtures'] if f['id'] == fid), None)
            if ex is not None and 'Records before tip-off' not in ex.get('story', ''): ex['story'] = story  # fill in the records story
            if fid not in have:
                out.append({'sport': 'nba', 'date': day.isoformat(), 'home': hn, 'away': wn, 'comp': 'NBA', 'state': 'done', 'vid': '',
                            'id': fid, 'season': '2026-27', 'story': story, 'vids': []})
        hw = int(h.get('winner') is True)
        for n, won in ((hn, hw), (wn, 1 - hw)):
            x = rec.setdefault(n, [0, 0]); x[0 if won else 1] += 1
        met[frozenset((hn, wn))] = met.get(frozenset((hn, wn)), 0) + 1
    day += datetime.timedelta(days=1)
names = set(d['teams']['nba'])
print('new games', len(out), 'unknown teams', {g[k] for g in out for k in ('home', 'away')} - names)
d['fixtures'] += out
json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1)
