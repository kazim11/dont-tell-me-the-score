"""Spoiler-free Watch score for Formula 1 sessions (Kazim, 23 Dec 2026): drama measured from how the session unfolded, not who did well.
Data: OpenF1 (api.openf1.org), free, no key. Only COUNTS are kept: overtakes, lead changes, safety cars, red flags, rain, retirements, a
closeness number, plus an ESPN news-coverage count. No driver, team, position or result is ever stored, printed or logged.
Method (same shape as the other leagues): total = 40% stakes (known before the session) + 60% drama (percentile among the same kind of
session), then ranked into the five levels with score.band(). Race and Sprint drama: overtakes per lap 30%, late-session overtakes 15%,
lead changes 10%, safety cars and red flags 15%, closeness of the finish 10%, retirements 10%, rain 10%. Qualifying and Sprint Qualifying:
red flags 40%, rain 30%, closeness of the fight for pole 30%. News coverage nudges drama by up to 10% once five rounds have a count.
Usage: python3 -I f1score.py data.json [--write] [--baseline N]   (N = how many past rounds to measure for the baseline, default 10)"""
import sys, os, re, json, time, datetime, urllib.request
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import score as S, f1 as F
OF = "https://api.openf1.org/v1/"
METRICS = os.path.join(here, 'f1_metrics.json')  # {session id: {numbers}} counts only
NEWS = os.path.join(here, 'f1_news.json')        # {session id: article count}
NAME = {'Qualifying': 'Qualifying', 'Sprint Qualifying': 'Sprint Qualifying', 'Sprint': 'Sprint', 'Race': 'Race'}  # card name -> OpenF1 session_name
BASE = {'Race': 50, 'Sprint': 35, 'Qualifying': 30, 'Sprint Qualifying': 20}
MARQUEE = F.MARQUEE

def of(path, **q):
    url = OF + path + '?' + '&'.join(f"{k}={v}" for k, v in q.items())
    for i in range(5):
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404: return []  # OpenF1 answers 404 for 'no rows'
            time.sleep(3 * (i + 1))
        except Exception: time.sleep(3 * (i + 1))
    raise RuntimeError('OpenF1 unavailable')

def secs(v):
    """gap value from OpenF1: a number of seconds, or text such as '+1 LAP' (treated as a big gap)."""
    try: return float(v)
    except Exception: return 60.0

def measure(sk, kind):
    """Counts for one finished session. Returns None while OpenF1 has no results yet."""
    res = of('session_result', session_key=sk)
    if not res: return None
    rc = of('race_control', session_key=sk); wx = of('weather', session_key=sk)
    red = sum(1 for m in rc if (m.get('flag') or '').upper() == 'RED')
    rain = 1 if any((w.get('rainfall') or 0) > 0 for w in wx) else 0
    def gap2():  # closeness: seconds between first and second (qualifying: the last part of the session)
        g = [r for r in res if r.get('position') == 2]
        if not g: return 5.0
        v = g[0].get('gap_to_leader'); v = v[-1] if isinstance(v, list) and v else v
        return min(secs(v), 30.0)
    if kind in ('Qualifying', 'Sprint Qualifying'): return {'red': red, 'rain': rain, 'gap': round(gap2(), 3)}
    ot = of('overtakes', session_key=sk); pos = of('position', session_key=sk)
    laps = max([r.get('number_of_laps') or 0 for r in res] + [1])
    sc = sum(1 for m in rc if (m.get('category') or '') == 'SafetyCar' and 'DEPLOYED' in (m.get('message') or '').upper()
             and 'VIRTUAL' not in (m.get('message') or '').upper())
    vsc = sum(1 for m in rc if 'VIRTUAL SAFETY CAR' in (m.get('message') or '').upper() and 'DEPLOYED' in (m.get('message') or '').upper())
    dnf = sum(1 for r in res if r.get('dnf'))
    ds = sorted(p['date'] for p in pos) if pos else []
    late = 0
    if ds:
        t0, t1 = [datetime.datetime.fromisoformat(x.replace('Z', '+00:00')) for x in (ds[0], ds[-1])]
        cut = t0 + (t1 - t0) * 0.8
        late = sum(1 for o in ot if datetime.datetime.fromisoformat(o['date'].replace('Z', '+00:00')) > cut)
    lead, cur, t0s = 0, None, None
    for p in sorted(pos, key=lambda x: x['date']):
        if t0s is None: t0s = datetime.datetime.fromisoformat(p['date'].replace('Z', '+00:00'))
        if p['position'] == 1:
            if cur is not None and p['driver_number'] != cur and (datetime.datetime.fromisoformat(p['date'].replace('Z', '+00:00')) - t0s).total_seconds() > 180: lead += 1
            cur = p['driver_number']
    return {'otl': round(len(ot) / laps, 3), 'late': late, 'lead': lead, 'sc': sc + 0.5 * vsc, 'red': red, 'gap': round(gap2(), 3), 'dnf': dnf, 'rain': rain}

def pct(vals, x, higher=True):
    n = len(vals)
    if n < 2: return 50.0
    a = sum(1 for y in vals if (y < x if higher else y > x)); e = sum(1 for y in vals if y == x)
    return 100.0 * (a + 0.5 * e) / n

def drama(m, pool, kind):
    q = kind in ('Qualifying', 'Sprint Qualifying')
    col = lambda k: [p[k] for p in pool if k in p]
    P = lambda k, hi=True: pct(col(k), m[k], hi)
    if q: return 0.4 * P('red') + 0.3 * P('rain') + 0.3 * P('gap', False)
    return (0.30 * P('otl') + 0.15 * P('late') + 0.10 * P('lead') + 0.15 * pct([p['sc'] + p['red'] for p in pool if 'sc' in p], m['sc'] + m['red'])
            + 0.10 * P('gap', False) + 0.10 * P('dnf') + 0.10 * P('rain'))

def stakes(f):
    st = BASE[f['away']]
    rnd = f['week'] % 100; total = int(re.search(r'of (\d+)', f['story']).group(1)) if re.search(r'of (\d+)', f['story']) else 24
    if rnd == 1 or rnd == total: st += 25 if f['away'] in ('Race', 'Sprint') else 10  # the opener and the finale lift the races most
    if any(x in F.key_of(f['home']).split() for x in MARQUEE): st += 10
    if 'sprint weekend' in f['story'].lower(): st += 5
    return min(st, 100)

def news_count(f):
    """ESPN F1 news articles about this Grand Prix in the three days after the session. Counts only; headlines are never kept."""
    try:
        arts = F.get("https://site.api.espn.com/apis/site/v2/sports/racing/f1/news?limit=100").get('articles', [])
    except Exception: return None
    ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')); key = F.key_of(f['home'])
    pubs = [datetime.datetime.fromisoformat(a['published'].replace('Z', '+00:00')) for a in arts]
    if not pubs or min(pubs) > ko: return None  # the feed only holds the latest 50 articles: if it does not reach back to this session, the count would be wrong
    n = 0
    for a in arts:
        pub = datetime.datetime.fromisoformat(a['published'].replace('Z', '+00:00'))
        if ko <= pub <= ko + datetime.timedelta(days=3) and key in F.plain((a.get('headline') or '') + ' ' + (a.get('description') or '')): n += 1
    return n

def session_keys(year, baseline_rounds):
    """{fixture id: (session_key, kind)} for the season's finished sessions in the last N rounds, via ESPN rounds matched to OpenF1 meetings by start date."""
    meetings = of('meetings', year=year)
    out = {}
    rounds = F.season_events(year)
    done = [x for x in rounds if all(c['status']['type'].get('completed') for c in x[2]['competitions'] if c['type']['abbreviation'] in F.SESSIONS)]
    for rnd, total, e in done[-baseline_rounds:]:
        d0 = e['date'][:10]
        mt = next((m for m in meetings if abs((datetime.date.fromisoformat(m['date_start'][:10]) - datetime.date.fromisoformat(d0)).days) <= 1 and not m.get('is_cancelled')), None)
        if not mt: continue
        ss = {s['session_name']: s['session_key'] for s in of('sessions', meeting_key=mt['meeting_key'])}
        for f in F.sessions_of(rnd, total, e):
            if NAME[f['away']] in ss: out[f['id']] = (ss[NAME[f['away']]], f['away'], f)
    return out

def run(data, write=False, baseline=10):
    d = json.load(open(data)); fx = [f for f in d['fixtures'] if f['sport'] == 'f1']
    try: M = json.load(open(METRICS))
    except Exception: M = {}
    try: N = json.load(open(NEWS))
    except Exception: N = {}
    years = sorted({int(f['season']) for f in fx if f['state'] == 'done'} or {datetime.date.today().year})
    keys = {}
    for y in years: keys.update(session_keys(y, baseline))
    new = 0
    for fid, (sk, kind, f) in keys.items():
        if fid in M: continue
        m = measure(sk, kind)
        if m: M[fid] = dict(m, kind=kind, stakes=stakes(f)); new += 1
    json.dump(M, open(METRICS, 'w'), indent=1)
    # news coverage for finished races (recorded once, 24 hours or more after the session)
    now = datetime.datetime.now(datetime.timezone.utc)
    for f in fx:
        if f['state'] == 'done' and f['id'] not in N and f['away'] in ('Race', 'Sprint') and now - datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) > datetime.timedelta(hours=24):
            c = news_count(f)
            if c is not None: N[f['id']] = c
    json.dump(N, open(NEWS, 'w'), indent=1)
    nvals = list(N.values()); use_news = len(nvals) >= 5
    items = []
    for fid, m in M.items():
        pool = [p for p in M.values() if p['kind'] == m['kind']]
        dr = drama(m, pool, m['kind'])
        if use_news and fid in N: dr = 0.9 * dr + 0.1 * pct(nvals, N[fid])
        items.append((fid, 0.4 * m['stakes'] + 0.6 * dr, m['stakes']))
    rated = S.band(items) if items else {}
    n = 0
    for f in fx:
        if f['id'] in rated and f['state'] == 'done':
            r, sc = rated[f['id']]
            if f.get('rating') != r or f.get('score') != sc: f['rating'], f['score'] = r, sc; n += 1
    if write: json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1)
    return {'measured now': new, 'sessions measured': len(M), 'rated in app': sum(1 for f in fx if f.get('rating')), 'changed': n, 'news counts': len(N)}

if __name__ == '__main__':
    bl = int(sys.argv[sys.argv.index('--baseline') + 1]) if '--baseline' in sys.argv else 10
    print(run(sys.argv[1], '--write' in sys.argv, bl))
