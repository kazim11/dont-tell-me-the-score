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

def nba_season(day):
    y = day.year if day.month >= 8 else day.year - 1  # season starts in October; no hard-coded year, so next season needs no code change
    return f'{y}-{(y + 1) % 100:02d}'

def season_of(dt):
    y = dt.year if dt.month >= 7 else dt.year - 1
    return f"{y}-{(y + 1) % 100:02d}"

def events(code, start, end):
    """Scoreboard events for a date range. One call when ESPN answers it, otherwise one call a day (ESPN sometimes refuses ranges)."""
    try:
        r = get(f"{API}{code}/scoreboard?limit=300&dates={start:%Y%m%d}-{end:%Y%m%d}")
        if 'events' in r: return r['events']
    except Exception:
        pass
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
    new = []; seen = set()
    evs = events(code, start - datetime.timedelta(days=1), end + datetime.timedelta(days=1))
    for e in sorted(evs, key=lambda e: e['date']):
        if sport == 'ucl' and e.get('season', {}).get('slug') != 'league-phase': continue  # knockouts need their own labels
        if e['status']['type']['name'] in ('STATUS_CANCELED',): continue
        c = e['competitions'][0]
        h = next((x for x in c['competitors'] if x['homeAway'] == 'home'), None)
        a = next((x for x in c['competitors'] if x['homeAway'] == 'away'), None)
        if not h or not a: continue
        utc = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
        local = utc.astimezone(ZoneInfo(tz)).date()
        seen.add((h['team']['displayName'], a['team']['displayName'], local.isoformat()))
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
    if evs:  # a game ESPN no longer lists on its date (moved or removed) is dropped so the list stays true
        for f in [f for f in fixtures if f['sport'] == sport and f['state'] == 'pre' and start <= datetime.date.fromisoformat(f['date']) <= end]:
            if (f['home'], f['away'], f['date']) not in seen: fixtures.remove(f)
    return new


def build_nba_upcoming(fixtures, days=None):
    """Upcoming NBA games from today to the end of next Monday to Sunday week (US Eastern), so the next week that has not started can show folded: teams, tip-off time and venue only. No records and no results."""
    have = {f['id'] for f in fixtures}; new = []
    et = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
    if days is None: days = (6 - et.weekday()) + 7  # to the Sunday of next week
    for n in range(days + 1):
        day = et + datetime.timedelta(days=n)
        try: evs = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={day:%Y%m%d}").get('events', [])
        except Exception: continue
        for e in evs:
            if e.get('season', {}).get('type') != 2 or e['status']['type']['name'] != 'STATUS_SCHEDULED': continue
            c = e['competitions'][0]
            h = next((x for x in c['competitors'] if x['homeAway'] == 'home'), None); a = next((x for x in c['competitors'] if x['homeAway'] == 'away'), None)
            if not h or not a: continue
            fid = f"nba-{day.isoformat()}-{slug(h['team'])}"
            if fid in have: continue
            venue = e.get('venue', {}).get('fullName') or c.get('venue', {}).get('fullName')
            utc = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
            new.append({'id': fid, 'sport': 'nba', 'date': day.isoformat(), 'ko': utc.strftime('%Y-%m-%dT%H:%M:%SZ'), 'home': h['team']['displayName'],
                        'away': a['team']['displayName'], 'comp': 'NBA', 'state': 'pre', 'vid': '', 'season': nba_season(day),
                        'story': f"{a['team']['displayName']} visit {venue}." if venue else f"{a['team']['displayName']} visit {h['team']['displayName']}.", 'vids': []})
            have.add(fid)
    return new
