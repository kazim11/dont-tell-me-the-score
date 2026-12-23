"""Formula 1: fixtures from ESPN's racing/f1 scoreboard and highlight links from two YouTube channels (Sky Sports F1 and the official
FORMULA 1 channel, Kazim 23 Dec 2026).

Model: one fixture per watchable session of a round (Qualifying, Sprint Qualifying, Sprint, Race). Practice is left out.
  home = the Grand Prix ("Las Vegas Grand Prix"), away = the session ("Race"), week = season * 100 + round, comp = "Formula 1".
Only fixture facts are read from ESPN: event name, circuit, session type, start time, status. Competitors, positions, times and every
other result field are never read, stored or printed. Video titles are used privately for matching and are never stored or printed.

Usage: python3 -I f1.py data.json [--backfill N] [--link] [--all] [--write]
  --backfill N  also add the last N rounds that have started (first run only)
  --link        link highlight videos (needs env YOUTUBE_API_KEY); --all also searches sessions older than 48 hours
Library: sync(fixtures, today, backfill=0) -> added count; link(fixtures, all_=False, depth=50) -> linked count."""
import sys, os, re, json, datetime, unicodedata, urllib.request
from zoneinfo import ZoneInfo
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
API = "https://site.api.espn.com/apis/site/v2/sports/racing/f1/scoreboard"
UK = ZoneInfo('Europe/London')
SESSIONS = {'Qual': 'Qualifying', 'SS': 'Sprint Qualifying', 'SR': 'Sprint', 'Race': 'Race'}  # ESPN session code -> card name
SLUG = {'Qualifying': 'qualifying', 'Sprint Qualifying': 'sprint-qualifying', 'Sprint': 'sprint', 'Race': 'race'}
SPONSORS = ['Qatar Airways', 'Heineken', 'Aramco', 'Gulf Air', 'STC', 'Crypto.com', 'Lenovo', 'MSC Cruises', 'Moët & Chandon', 'AWS', 'Pirelli',
            'Tag Heuer', 'Singapore Airlines', 'Etihad Airways', 'Louis Vuitton', 'Hard Rock', 'Rolex', 'Emirates', 'Allwyn', 'Ray-Ban', 'Mastercard',
            'Qatar']  # title sponsors ESPN puts in front of the Grand Prix name ('Qatar Airways Qatar Grand Prix' keeps its place name)
CC = {'Australia': 'au', 'Austria': 'at', 'Azerbaijan': 'az', 'Bahrain': 'bh', 'Belgium': 'be', 'Brazil': 'br', 'Britain': 'gb', 'Canada': 'ca', 'China': 'cn',
      'Hungary': 'hu', 'Italy': 'it', 'Japan': 'jp', 'Malaysia': 'my', 'Mexico': 'mx', 'Monaco': 'mc', 'Netherlands': 'nl', 'Portugal': 'pt', 'Qatar': 'qa',
      'Saudi Arabia': 'sa', 'Singapore': 'sg', 'Spain': 'es', 'Türkiye': 'tr', 'USA': 'us', 'United Arab Emirates': 'ae'}  # host country -> flag file logos/flags/xx.svg
MARQUEE = {'monaco', 'british', 'italian', 'belgian'}  # circuits with a big name; with the opener and the finale, these Races get the Big game mark

def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)

def plain(s):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).strip()

def gp_name(name):
    """'Heineken Las Vegas Grand Prix' -> 'Las Vegas Grand Prix'. A name that starts with its own country keeps it ('Qatar Airways Qatar Grand Prix' -> 'Qatar Grand Prix')."""
    n = name.strip()
    for s in sorted(set(SPONSORS), key=len, reverse=True):
        if n.lower().startswith(s.lower() + ' ') and 'grand prix' in n.lower()[len(s):]:
            rest = n[len(s):].strip()
            if rest.lower() == 'grand prix': continue  # 'Qatar Grand Prix' itself: the 'sponsor' is the place
            n = rest
    return n

def key_of(name):
    """The words a video title uses for this Grand Prix: 'Las Vegas Grand Prix' -> 'las vegas'."""
    return plain(re.sub(r'(?i)\s*grand prix.*$', '', name))

def season_events(year):
    """Rounds of a season, in date order, cancelled ones left out: [(round, total, event)]"""
    evs = [e for e in get(f"{API}?dates={year}&limit=100").get('events', [])
           if not all(c['status']['type']['name'] == 'STATUS_CANCELED' for c in e['competitions'])]
    evs.sort(key=lambda e: e['date'])
    return [(i + 1, len(evs), e) for i, e in enumerate(evs)]

def sessions_of(rnd, total, e):
    """Fixtures for the watchable sessions of one round. Only names, times, circuit and status are read."""
    gp = gp_name(e['name']); year = int(e['season']['year']); circ = e.get('circuit') or {}
    sprint = any(c['type']['abbreviation'] == 'SS' for c in e['competitions'])
    place = ', '.join(x for x in (circ.get('fullName'), (circ.get('address') or {}).get('country')) if x)
    out = []
    for c in e['competitions']:
        sess = SESSIONS.get(c['type']['abbreviation'])
        if not sess: continue
        ko = datetime.datetime.fromisoformat(c['date'].replace('Z', '+00:00'))
        st = c['status']['type']; name = st['name']
        state = 'done' if st.get('completed') else 'postponed' if name in ('STATUS_CANCELED', 'STATUS_POSTPONED') else 'pre'
        date = ko.astimezone(UK).date().isoformat()
        story = f"Round {rnd} of {total}." + (f" {place}." if place else '') + (' A sprint weekend.' if sprint else '')
        f = {'id': f"f1-{date}-{plain(gp).replace(' ', '-')}-{SLUG[sess]}", 'sport': 'f1', 'date': date, 'ko': ko.strftime('%Y-%m-%dT%H:%M:%SZ'),
             'home': gp, 'away': sess, 'comp': 'Formula 1', 'state': state, 'vid': '', 'season': str(year), 'week': year * 100 + rnd, 'story': story, 'vids': []}
        cc = CC.get((circ.get('address') or {}).get('country'))
        if cc: f['cc'] = cc
        if state == 'pre': f['tv'] = ['Sky Sports F1']  # every session is live on Sky Sports F1 in the UK
        if sess == 'Race' and state == 'pre' and (rnd == 1 or rnd == total or any(m in key_of(gp).split() for m in MARQUEE)): f['big'] = 1
        out.append(f)
    return sorted(out, key=lambda f: f['ko'])

def sync(fixtures, today, backfill=0):
    """Add rounds (the last `backfill` that have started, the next round, and any round starting within 30 days) and update session states."""
    have = {f['id']: f for f in fixtures if f['sport'] == 'f1'}; added = 0; flipped = 0
    seasons = []
    for y in (today.year - 1, today.year, today.year + 1):
        try: seasons.append(season_events(y))
        except Exception: pass
    allr = [(r, t, e) for s in seasons for (r, t, e) in s]
    allr.sort(key=lambda x: x[2]['date'])
    start = lambda e: datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00')).date()
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    started = [x for x in allr if start(x[2]) <= today]; coming = [x for x in allr if start(x[2]) > today]
    want = {id(x) for x in started[-backfill:]} if backfill else set()
    if coming: want.add(id(coming[0]))
    want |= {id(x) for x in coming if (start(x[2]) - today).days <= 30}
    for x in allr:
        for f in sessions_of(*x):
            if f['id'] in have:  # existing session: state (and a moved start time) only; never touch a linked video
                h = have[f['id']]
                if f['state'] != h['state'] and h['state'] != 'done': h['state'] = f['state']; flipped += 1
                if f['ko'] != h['ko']: h['ko'] = f['ko']
                if f.get('tv') and h['state'] == 'pre': h['tv'] = f['tv']
                elif h['state'] != 'pre': h.pop('tv', None)
                if f.get('cc') and not h.get('cc'): h['cc'] = f['cc']
                if f.get('big') and h['state'] == 'pre' and not h.get('vid'): h['big'] = 1
                elif h.get('big') and (h['state'] != 'pre' or h.get('vid')): h.pop('big', None)
            elif id(x) in want:
                fixtures.append(f); have[f['id']] = f; added += 1
    return added, flipped

# ---- highlights --------------------------------------------------------------------------------------------------------------------
CHANNELS = [('UC3kxJQ9RfaS5CKeYbbFMi4Q', 'Sky Sports F1'), ('UCB_qr75-ydFVKSF9Dmo6izg', 'Formula 1')]  # Kazim 23 Dec 2026
MAX_LEN, MIN_LEN = 30 * 60, 120
# Kazim 23 Dec: Sky Sports F1 plays fine in the app on his UK phone (the US container's embed-page test wrongly says no for UK-only content,
# so it is not used here); the official FORMULA 1 channel does not embed, so it opens on YouTube with the spoiler warning.
LINK_ONLY = {'Formula 1'}
OTHER = re.compile(r'\b(f2|f3|f1 academy|academy|formula 2|formula 3|porsche|supercup|w series|reaction|preview|classic|onboard)\b')
TAIL = {'qualifying': 'Qualifying', 'sprint qualifying': 'Sprint Qualifying', 'sprint shootout': 'Sprint Qualifying', 'sprint': 'Sprint', 'sprint race': 'Sprint',
        'race': 'Race', 'extended': 'Race', 'extended race': 'Race'}
TAILS = '|'.join(sorted(TAIL, key=len, reverse=True))

def session_of(title, f):
    """True when this title is the highlights of this fixture's session. Titles are read in memory only. Two shapes are known:
    official:  'Race Highlights | 2026 Las Vegas Grand Prix'     Sky:  '<headline> | Las Vegas Grand Prix Race Highlights'
    The Grand Prix name must be this fixture's, the session word must be this fixture's, and no junior-series or preview word may appear."""
    t = plain(title)
    if OTHER.search(t): return False
    g = re.escape(key_of(f['home']))
    m = re.match(rf'^({TAILS}) highlights (20\d\d) {g} grand prix$', t) or re.search(rf'(?:^| ){g} grand prix ({TAILS}) highlights\b', t)
    if not m: return False
    if m.lastindex == 2 and m.group(2) != f['season']: return False  # an earlier year's classic
    return TAIL[m.group(1)] == f['away']

def link(fixtures, all_=False, depth=50):
    """Add Sky Sports F1 and FORMULA 1 highlight videos to finished sessions that have none. Only sessions that finished in the last
    48 hours are searched (Kazim 21 Dec) unless all_ is set. A session that already has a video is never searched again.
    Returns {session count linked, units used}."""
    import ytapi
    from ytapi import playlist_ids, details, uk_ok
    try: blocked = set(json.load(open(os.path.join(here, 'uk_blocked.json'))))
    except Exception: blocked = set()
    now = datetime.datetime.now(datetime.timezone.utc)
    todo = [f for f in fixtures if f['sport'] == 'f1' and f['state'] == 'done' and not f.get('vid') and not f.get('ext') and f.get('ko')
            and (all_ or now - datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) <= datetime.timedelta(hours=48 + 3))]
    if not todo: return 0, 0
    u0 = ytapi.UNITS
    pool = {}
    for cid, label in CHANNELS:
        for i, v in details(playlist_ids('UU' + cid[2:], depth)).items():
            if v['chid'] == cid: v['src'] = label; pool[i] = v
    n = 0
    for f in todo:
        ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')); best = {}
        for i, v in pool.items():
            pub = datetime.datetime.fromisoformat(v['pub'].replace('Z', '+00:00'))
            if not (ko - datetime.timedelta(hours=2) <= pub <= ko + datetime.timedelta(days=6)): continue
            if not (MIN_LEN <= v['len'] <= MAX_LEN) or v['live'] != 'none' or not uk_ok(v) or i in blocked: continue
            if not session_of(v['title'], f): continue
            if v['src'] not in best or v['len'] > best[v['src']][1]['len']: best[v['src']] = (i, v)
        if best:  # Sky Sports F1 plays in the app (vids); the official channel opens on YouTube (ext), like the NFL
            vids, ext = [], []
            for i, v in sorted(best.values(), key=lambda x: -x[1]['len']):
                if v['src'] not in LINK_ONLY: vids.append({'id': i, 'src': v['src'], 'len': v['len'], 'pub': v['pub'].replace('+00:00', 'Z')})
                else: ext.append({'src': v['src'], 'url': 'https://www.youtube.com/watch?v=' + i, 'len': v['len']})
            f['vids'] = vids; f['vid'] = vids[0]['id'] if vids else ''
            if ext: f['ext'] = ext
            f.pop('big', None); n += 1
    return n, ytapi.UNITS - u0

if __name__ == '__main__':
    path = sys.argv[1]; d = json.load(open(path)); args = sys.argv[2:]
    bf = int(args[args.index('--backfill') + 1]) if '--backfill' in args else 0
    a, fl = sync(d['fixtures'], datetime.date.today(), bf); print('f1 sessions added', a, 'states changed', fl)
    if '--link' in args:
        n, u = link(d['fixtures'], '--all' in args, 200 if '--all' in args else 50); print('f1 sessions linked', n, 'units', u)
    done = [f for f in d['fixtures'] if f['sport'] == 'f1' and f['state'] == 'done']
    print('f1 played sessions', len(done), 'with a video', sum(1 for f in done if f.get('vid')), 'two sources', sum(1 for f in done if len({e['src'] for e in f.get('vids', [])}) >= 2))
    if '--write' in args:
        json.dump(d, open(path, 'w'), ensure_ascii=False, indent=1); print('written')
