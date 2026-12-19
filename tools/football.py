"""Add upcoming EPL, La Liga and Champions League league-phase fixtures from ESPN's scoreboard (like build_nba.py does for the
NBA). Writes only fixture facts: teams, date, kick-off, venue, matchweek. No tables and no results.
Prints nothing about teams or results; update.py prints counts."""
import re, json, datetime, unicodedata, urllib.request
from zoneinfo import ZoneInfo
API = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
LEAGUE = {'epl': ('eng.1', 'Premier League', 'Europe/London'), 'laliga': ('esp.1', 'La Liga', 'Europe/Madrid'),
          'ucl': ('uefa.champions', 'Champions League', 'Europe/London')}

def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)

def slug(t):
    for l in t.get('links', []):
        m = re.search(r"/_/(?:name/\w+/|id/\d+/)([a-z0-9-]+)$", l.get('href', ''))
        if m: return m.group(1)
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t['displayName']).encode("ascii", "ignore").decode().lower()).strip("-")

def season_of(dt):
    y = dt.year if dt.month >= 7 else dt.year - 1
    return f"{y}-{(y + 1) % 100:02d}"

def events(code, start, end):
    """Scoreboard for a date range, one call (falls back to one call a day)."""
    try:
        return get(f"{API}{code}/scoreboard?limit=300&dates={start:%Y%m%d}-{end:%Y%m%d}").get('events', [])
    except Exception:
        out, day = [], start
        while day <= end:
            try: out += get(f"{API}{code}/scoreboard?dates={day:%Y%m%d}").get('events', [])
            except Exception: pass
            day += datetime.timedelta(days=1)
        return out

def build(fixtures, sport, start, end, skip_ucl_knockouts=True):
    code, comp, tz = LEAGUE[sport]
    have = {f['id'] for f in fixtures}
    known = [f for f in fixtures if f['sport'] == sport]
    new = []
    for e in sorted(events(code, start - datetime.timedelta(days=1), end + datetime.timedelta(days=1)), key=lambda e: e['date']):
        if sport == 'ucl' and e.get('season', {}).get('slug') != 'league-phase': continue  # knockouts need their own labels
        if e['status']['type']['name'] in ('STATUS_CANCELED',): continue
        c = e['competitions'][0]
        h = next((x for x in c['competitors'] if x['homeAway'] == 'home'), None)
        a = next((x for x in c['competitors'] if x['homeAway'] == 'away'), None)
        if not h or not a: continue
        utc = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
        local = utc.astimezone(ZoneInfo(tz)).date()
        if not (start <= local <= end): continue
        fid = f"{sport}-{local.isoformat()}-{slug(h['team'])}"
        if fid in have: continue
        teams = {h['team']['displayName'], a['team']['displayName']}
        # matchweek: join the nearest week (within 4 days) where neither team already plays, else start the next one
        best = None
        for k in known:
            gap = abs((datetime.date.fromisoformat(k['date']) - local).days)
            if gap <= 4 and not any(x['week'] == k['week'] and teams & {x['home'], x['away']} for x in known):
                if best is None or gap < best[0]: best = (gap, k['week'])
        week = best[1] if best else max([k['week'] for k in known if k['date'] < local.isoformat()] or [0]) + 1
        if sport == 'ucl' and week > 8: continue
        if sport == 'ucl' and best is None and any(k['week'] == week for k in known): pass
        num = 1 + max([k.get('num', 0) for k in known if k['week'] == week] or [0])
        venue = e.get('venue', {}).get('fullName') or c.get('venue', {}).get('fullName')
        story = f"{a['team']['displayName']} visit {venue}." if venue else f"{a['team']['displayName']} visit {h['team']['displayName']}."
        f = {'id': fid, 'sport': sport, 'date': local.isoformat(), 'ko': utc.strftime('%Y-%m-%dT%H:%M:%SZ'),
             'home': h['team']['displayName'], 'away': a['team']['displayName'], 'comp': comp, 'state': 'pre', 'vid': '',
             'season': season_of(utc), 'week': week, 'num': num, 'story': story, 'vids': []}
        new.append(f); known.append(f); have.add(fid)
    return new
