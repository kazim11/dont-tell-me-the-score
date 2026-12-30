"""Routine data update, run by .github/workflows/update-data.yml (no AI). Safe for a public log: it prints counts only,
never titles, teams, scores or results.  Usage: python3 -I tools/update.py data.json
Steps: 1 mark finished or postponed games, 2 add new NBA games, 3 link highlight videos (14-day window, no
fallback), 4 re-rate. Needs env YOUTUBE_API_KEY."""
import sys, time, os, re, json, subprocess, datetime, unicodedata, urllib.request
FAST = '--fast' in sys.argv
LITE = '--lite' in sys.argv  # test-branch pushes: cheap run (newest uploads only, no second-source search)
SPORTS = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--sports=')), None)  # fast lane: only these leagues are due  # fast lane: only flips, new NBA games at night, videos (newest 50 uploads), ratings if a game finished
here = os.path.dirname(os.path.abspath(__file__)); data = os.path.abspath(sys.argv[1])
API = "https://site.api.espn.com/apis/site/v2/sports/"
PATH = {'epl': 'soccer/eng.1', 'laliga': 'soccer/esp.1', 'ucl': 'soccer/uefa.champions', 'nba': 'basketball/nba', 'nfl': 'football/nfl', 'f1': 'racing/f1'}

def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)

def slug(t):
    for l in t.get('links', []):
        m = re.search(r"/_/(?:name/\w+/|id/\d+/)([a-z0-9-]+)$", l.get('href', ''))
        if m: return m.group(1)
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t['displayName']).encode("ascii", "ignore").decode().lower()).strip("-")

def run(*cmd, quiet=False):
    for attempt in range(3):  # a dropped connection or a one-off API error is retried twice before the step counts as failed
        r = subprocess.run([sys.executable, '-I', *cmd], capture_output=True, text=True, cwd=here)
        if r.returncode in (0, 3) or attempt == 2: break
        time.sleep(30 * (attempt + 1))
    if r.returncode == 3 and ('collect_api' in cmd[0] or 'hl_delay' in cmd[0] or 'regions' in cmd[0]):  # every YouTube key is out of quota: skip the video step, keep the rest
        print('YouTube quota used up: video step skipped until 08:00 UK'); return ''
    if r.returncode:  # only the last line of the error is shown (error type, never data)
        last = (r.stderr.strip().splitlines() or [''])[-1][:160]
        sys.exit(f"step failed: {os.path.basename(cmd[0])} (exit {r.returncode}) {last}")
    return r.stdout

# 1. finished / postponed
d = json.load(open(data)); today = datetime.date.today().isoformat(); cache = {}; kos = 0; flipped = {'done': 0, 'postponed': 0}
for f in d['fixtures']:
    if f['sport'] == 'f1': continue  # Formula 1 sessions are refreshed by f1.py (step 1c)
    if not ((f['state'] == 'pre' and f['date'] <= today) or not f.get('ko')): continue  # also fills in missing kick-off times
    key = (f['sport'], f['date'])
    if key not in cache:
        try: cache[key] = get(f"{API}{PATH[f['sport']]}/scoreboard?dates={f['date'].replace('-', '')}").get('events', [])
        except Exception: cache[key] = []
    for e in cache[key]:
        h = next((c for c in e['competitions'][0]['competitors'] if c['homeAway'] == 'home'), None)
        if not h or f"{f['sport']}-{f['date']}-{slug(h['team'])}" != f['id']: continue
        if not f.get('ko'): f['ko'] = e['date'].replace('Z', ':00Z') if len(e['date']) == 17 else e['date']; kos += 1
        if f['state'] != 'pre' or f['date'] > today: continue
        t = e['status']['type']
        if t.get('completed'): f['state'] = 'done'; flipped['done'] += 1
        elif t.get('name') == 'STATUS_POSTPONED': f['state'] = 'postponed'; flipped['postponed'] += 1
# 1b. upcoming fixtures: football for the next 60 days, NBA for the next 3 days (full runs only)
sys.path.insert(0, here); import football
added = {}
for sp in (() if FAST else ('epl', 'laliga', 'ucl')):
    new = football.build(d['fixtures'], sp, datetime.date.today(), datetime.date.today() + datetime.timedelta(days=60))
    d['fixtures'] += new; added[sp] = len(new)
import nfl  # NFL: new fixtures for the next 3 weeks (US Eastern dates) and 'records before kick-off' once earlier weeks are final
if not FAST:
    et0 = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
    new = nfl.build(d['fixtures'], et0, et0 + datetime.timedelta(days=21)); d['fixtures'] += new; added['nfl'] = len(new)
    added['nfl stories'] = nfl.refresh_stories(d['fixtures'])
import f1  # Formula 1: new rounds (the next one, and any within 30 days) and session states, from ESPN's F1 scoreboard
if not FAST:
    try: a1, c1 = f1.sync(d['fixtures'], datetime.date.today()); added['f1'] = a1
    except BaseException as e: print('f1 fixtures skipped:', type(e).__name__)
else:
    try: f1.sync(d['fixtures'], datetime.date.today())  # fast lane: states only (new rounds wait for the full run)
    except BaseException as e: print('f1 states skipped:', type(e).__name__)
json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1)
if not FAST: n = football.build_nba_upcoming(d['fixtures']); d['fixtures'] += n; added['nba'] = len(n)
json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1)
print('finished', flipped['done'], 'postponed', flipped['postponed'], 'kick-off times filled', kos, 'new football fixtures', added)

# 2. new NBA games (US Eastern date is about today minus 5 hours)
NIGHT = FAST and not (0 <= datetime.datetime.now(datetime.timezone.utc).hour < 8)  # NBA games finish overnight (UK)
et = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()
nba_out = '' if NIGHT else run(os.path.join(here, 'build_nba.py'), data, (et - datetime.timedelta(days=3)).isoformat(), et.isoformat()).strip()
print(nba_out or 'NBA step skipped')

# 3. highlights, 4. ratings (score.py prints drama figures, so its output is discarded)
cflags = ['--depth=50', '--no-second'] if (FAST or LITE) else []
SP2 = ','.join(x for x in (SPORTS or '').split(',') if x and x != 'f1')  # f1 has its own linker (f1.py), collect_api knows only the team leagues
if FAST and SP2 == '': out = ''; print('no team league due: YouTube not called' if SPORTS != '' else 'no league due: YouTube not called')  # fast lane with only the overnight NBA window, or only Formula 1
else: out = run(os.path.join(here, 'collect_api.py'), data, *([SP2] if FAST and SP2 else []), '--write', *cflags)
if not FAST or 'f1' in (SPORTS or '').split(','):  # Formula 1 highlights: Sky Sports F1 and FORMULA 1, only sessions finished in the last 48 hours; counts only
    try:
        dd = json.load(open(data)); n1, u1 = f1.link(dd['fixtures'], depth=50)
        json.dump(dd, open(data, 'w'), ensure_ascii=False, indent=1); print('f1 sessions linked', n1, 'YouTube units', u1)
    except SystemExit as e:
        print('f1 video step skipped (YouTube quota or error)')
    except BaseException as e: print('f1 video step skipped:', type(e).__name__)
if not FAST:  # Formula 1 watch score: OpenF1 counts (overtakes, safety cars, gaps), never results; counts only
    try:
        import f1score; print('f1 watch score', f1score.run(data, True))
    except BaseException as e: print('f1 watch score skipped:', type(e).__name__)
if not (FAST and SP2 == ''):  # country tags and US-only sources (25 Dec 2026, UK / US switch); counts only
    for l in run(os.path.join(here, 'regions.py'), data, '--write').splitlines(): print(l)
for l in out.splitlines():
    if l.startswith(('YouTube units', 'units spent', 'second sources')): print(l)  # counts only
if not (FAST or LITE):  # measured upload delay per league, for the app's expected highlights time (units only for newly finished games)
    for l in run(os.path.join(here, 'hl_delay.py'), data, '--write', '--feeds').splitlines(): print(l)  # minutes and counts only
flags = [l.split()[1] for l in out.splitlines() if re.match(r'^[a-z]+-\d{4}-\d\d-\d\d-', l)]
now = datetime.datetime.now(datetime.timezone.utc)
late = [f['id'] for f in json.load(open(data))['fixtures'] if f['state'] == 'done' and not f.get('vid') and f.get('ko')
        and now - datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) > datetime.timedelta(hours=24)
        and now - datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) < datetime.timedelta(days=10)]
print('games still without a video after 24 hours:', len(late))
if os.environ.get('GITHUB_STEP_SUMMARY') and late:  # ids hold only the date and home club, never results
    open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('Still without a video after 24 hours: ' + ', '.join(late) + '\n')
try:  # BBC iPlayer links (Premier League). A change on the BBC page must never stop the YouTube update.
    import bbc
    dd = json.load(open(data)); a, k, x = bbc.link(dd['fixtures'])
    json.dump(dd, open(data, 'w'), ensure_ascii=False, indent=1)
    print('BBC links added', a, 'kept', k, 'dropped', x)
    dd = json.load(open(data)); dd['motd'] = bbc.motd(dd.get('motd'))
    json.dump(dd, open(data, 'w'), ensure_ascii=False, indent=1)
    print('Match of the Day episodes', len(dd['motd']))
except BaseException as e:
    print('BBC step skipped:', type(e).__name__)
try:  # when Match of the Day is on: times and channel only, from the BBC schedule
    import bbc
    dd = json.load(open(data)); dd['motd_next'] = bbc.schedule()
    json.dump(dd, open(data, 'w'), ensure_ascii=False, indent=1)
    print('Match of the Day airings coming up', len(dd['motd_next']))
except BaseException as e:
    print('BBC schedule step skipped:', type(e).__name__)
_c = {}
for _f in json.load(open(data))['fixtures']:  # second-source report: counts per league only, never titles or results
    if _f['state'] == 'done': _k = _c.setdefault(_f['sport'], [0, 0, 0]); _k[min(len({e['src'] for e in _f.get('vids') or []}), 2)] += 1
print('sources per played game (none, one, two or more):', {k: tuple(v) for k, v in _c.items()})
print('videos checked', len(flags), 'without a video', flags.count('NONE'), 'short only', flags.count('SHORT'))
if not FAST or flipped['done'] or 'new games 0' not in nba_out.replace('NBA step skipped', 'new games 0'):
    try: run(os.path.join(here, 'score.py'), data, '--write')
    except SystemExit as e: print('rating step skipped, links are kept:', str(e)[:120])  # 26 Dec 2026: a network blip in this step must never throw away the videos already found
if not FAST:
    try: print(run(os.path.join(here, 'tv.py'), data, '--write').strip())  # UK TV channels for upcoming Premier League games: counts only
    except BaseException as e: print('tv step skipped:', type(e).__name__)
try: print(run(os.path.join(here, 'hype.py'), data).strip())  # big game marks: counts only
except BaseException as e: print('hype step skipped:', type(e).__name__)
try: print(run(os.path.join(here, 'preview.py'), data).strip())  # matchday preview text for upcoming matchdays: counts only
except BaseException as e: print('preview step skipped:', type(e).__name__)
try: print(run(os.path.join(here, 'report.py'), data).strip())  # pre-game report for upcoming big games: counts only
except BaseException as e: print('report step skipped:', type(e).__name__)
left = {s: sum(1 for f in json.load(open(data))['fixtures'] if f['sport'] == s and f['state'] == 'pre' and f['date'] >= today) for s in PATH}
print('upcoming fixtures in the app', left)
try: print(run(os.path.join(here, 'audit.py'), data).strip())  # counts only: home/away order and games missing a video
except BaseException as e: print('audit skipped:', type(e).__name__)
