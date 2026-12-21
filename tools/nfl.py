"""NFL fixtures and spoiler-free stories from ESPN's scoreboard (football/nfl), the same way build_nba.py and football.py do it.
Writes only fixture facts: teams, US Eastern date, kick-off, venue, week, and each side's record BEFORE kick-off (built from the
weeks before that game's week, so nothing from the game itself or its own week is used). Results are never stored or printed.
Regular season is weeks 1-18; playoffs are weeks 19-22 here (ESPN post-season week 1-4: Wild Card, Divisional, Conference championships, Super Bowl).
Usage: python3 -I nfl.py data.json FROM TO   (US Eastern dates, YYYY-MM-DD)  or import build()/stories()."""
import re, sys, json, datetime, unicodedata, urllib.request
from zoneinfo import ZoneInfo
API = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
ET = ZoneInfo('America/New_York')

def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)

def slug(t):
    for l in t.get('links', []):
        m = re.search(r"/_/(?:name/\w+/|id/\d+/)([a-z0-9-]+)$", l.get('href', ''))
        if m: return m.group(1)
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t['displayName']).encode("ascii", "ignore").decode().lower()).strip("-")

_wk = {}
def week_events(n):
    """Scoreboard events for an app week: 1-18 regular season, 19+ post-season (ESPN post-season week n-18)."""
    if n not in _wk:
        q = f"week={n}&seasontype=2" if n <= 18 else f"week={n - 18}&seasontype=3"
        try: _wk[n] = get(f"{API}?{q}&limit=100").get('events', [])
        except Exception: _wk[n] = None
    return _wk[n]

def app_week(e):
    """The app's week number for a scoreboard event."""
    return e['week']['number'] + (18 if e.get('season', {}).get('type') == 3 else 0)

def records_before(week):
    """{team: 'W-L' or 'W-L-T'} from finished games in weeks 1..week-1, or None when any earlier game is still unfinished."""
    rec = {}
    for n in range(1, min(week, 19)):  # playoff games use the final regular-season records
        evs = week_events(n)
        if evs is None: return None
        for e in evs:
            t = e['status']['type']
            if t['name'] in ('STATUS_POSTPONED', 'STATUS_CANCELED'): continue
            if not t.get('completed'): return None
            cs = e['competitions'][0]['competitors']
            w = [c for c in cs if c.get('winner') is True]
            for c in cs:
                r = rec.setdefault(c['team']['displayName'], [0, 0, 0])
                r[0 if c in w else 2 if not w else 1] += 1
    return {k: '%d-%d' % (v[0], v[1]) + ('-%d' % v[2] if v[2] else '') for k, v in rec.items()}

def rec_line(home, away, rec, week):
    return f" {'Regular season records' if week > 18 else 'Records before kick-off'}: {home} {rec[home]} and {away} {rec[away]}."

def story(home, away, venue, rec, week=1):
    s = f"{away} visit {venue}." if venue else f"{away} visit {home}."
    if rec and home in rec and away in rec: s += rec_line(home, away, rec, week)
    return s

def build(fixtures, start, end):
    """New regular-season fixtures whose US Eastern date is within start..end."""
    have = {f['id'] for f in fixtures}; new = []
    day = start
    while day <= end:
        try: evs = get(f"{API}?dates={day:%Y%m%d}&limit=100").get('events', [])
        except Exception: evs = []
        for e in evs:
            if e.get('season', {}).get('type') not in (2, 3) or e['status']['type']['name'] == 'STATUS_CANCELED': continue
            c = e['competitions'][0]
            h = next((x for x in c['competitors'] if x['homeAway'] == 'home'), None); a = next((x for x in c['competitors'] if x['homeAway'] == 'away'), None)
            if not h or not a: continue
            utc = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00')); et = utc.astimezone(ET).date()
            fid = f"nfl-{et.isoformat()}-{slug(h['team'])}"
            if fid in have or not (start <= et <= end): continue
            wk = app_week(e); rec = records_before(wk)
            venue = e.get('venue', {}).get('fullName') or c.get('venue', {}).get('fullName')
            new.append({'id': fid, 'sport': 'nfl', 'date': et.isoformat(), 'ko': utc.strftime('%Y-%m-%dT%H:%M:%SZ'),
                        'home': h['team']['displayName'], 'away': a['team']['displayName'], 'comp': 'NFL',
                        'state': 'done' if e['status']['type'].get('completed') else 'pre', 'vid': '', 'season': str(et.year if et.month >= 3 else et.year - 1), 'week': wk,
                        'story': story(h['team']['displayName'], a['team']['displayName'], venue, rec, wk), 'vids': []})
            have.add(fid)
        day += datetime.timedelta(days=1)
    return new

def refresh_stories(fixtures):
    """Add 'Records before kick-off' to NFL games whose story lacks it, once every earlier week is finished. Returns how many changed."""
    n = 0
    for f in fixtures:
        if f['sport'] != 'nfl' or 'ecords' in f.get('story', ''): continue
        rec = records_before(f['week'])
        if rec and f['home'] in rec and f['away'] in rec:
            f['story'] = f['story'].rstrip() + rec_line(f['home'], f['away'], rec, f['week']); n += 1
    return n

if __name__ == '__main__':
    path = sys.argv[1]; d = json.load(open(path))
    new = build(d['fixtures'], datetime.date.fromisoformat(sys.argv[2]), datetime.date.fromisoformat(sys.argv[3]))
    d['fixtures'] += new
    print('new games', len(new), 'stories updated', refresh_stories(d['fixtures']))
    json.dump(d, open(path, 'w'), ensure_ascii=False, indent=1)
