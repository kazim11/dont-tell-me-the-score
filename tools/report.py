"""Spoiler-free pre-game report for every upcoming big game. Usage: python3 -I tools/report.py data.json
Writes data['report'] = {fixture id: {"why": [...], "stakes": [...], "rv": "derby text or empty"}}.
Uses only what is known before kick-off: the big mark, hype rank, TV, a hand-kept derby list and league positions.
Visible by default: positions, per-game averages, attack and defence ranks, home or away record, facts.
"fm" (recent form, last results, earlier meetings this season) shows earlier results, so the page keeps it behind a
closed "Show form and past results" button with a warning. Nothing about the game itself is ever stored."""
import json, sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preview as P
import score as S

CODE = {'laliga': 'soccer/esp.1', 'epl': 'soccer/eng.1', 'ucl': 'soccer/uefa.champions', 'nba': 'basketball/nba', 'nfl': 'football/nfl'}


def positions(sport):
    """team -> league position (football) or conference seed (NBA, NFL)"""
    try:
        import score as S
        d = S.get(f"{S.STAND}/{CODE[sport]}/standings"); out = {}
        for ch in d.get('children', [d]):
            for e in ch['standings']['entries']:
                st = {s['name']: s.get('value') for s in e['stats']}
                r = st.get('rank') if sport in P.FOOT else st.get('playoffSeed')
                if r is not None: out[e['team']['displayName']] = int(r)
        return out
    except BaseException as e:
        print('report: no standings for', sport, type(e).__name__); return {}


SCHED = {}
CUT = ['9999']  # only games before this date are used, so the game itself can never leak in


def sched(sport, tid):
    """completed games of one team this season, oldest first: dict(d, home, opp, gf, ga)"""
    k = (sport, tid)
    if k not in SCHED:
        out = []
        try:
            for e in S.get(f"{S.API}/{CODE[sport]}/teams/{tid}/schedule")['events']:
                c = e['competitions'][0]
                if not c['status']['type'].get('completed'): continue
                me = next(x for x in c['competitors'] if str(x['team']['id']) == str(tid))
                op = next(x for x in c['competitors'] if x is not me)
                out.append({'d': e['date'][:10], 'home': me['homeAway'] == 'home', 'opp': op['team']['displayName'],
                            'gf': int(me['score']['value']), 'ga': int(op['score']['value'])})
        except BaseException as ex:
            print('report: no schedule for', sport, tid, type(ex).__name__)
        SCHED[k] = sorted(out, key=lambda x: x['d'])
    return [g for g in SCHED[k] if g['d'] < CUT[0]]


def table(sport):
    """team -> dict(id, pos, gp, gf, ga) from the standings, plus the number of teams"""
    out = {}
    try:
        d = S.get(f"{S.STAND}/{CODE[sport]}/standings")
        for ch in d.get('children', [d]):
            for e in ch['standings']['entries']:
                st = {s['name']: s.get('value') for s in e['stats']}
                r = st.get('rank') if sport in P.FOOT else st.get('playoffSeed')
                gp = (st.get('wins') or 0) + (st.get('losses') or 0) + (st.get('ties') or 0)
                pf = st.get('pointsFor'); pa = st.get('pointsAgainst')
                if gp and pf is not None and pa is not None and r is not None:
                    out[e['team']['displayName']] = {'id': e['team']['id'], 'pos': int(r), 'gp': int(gp), 'gf': pf / gp, 'ga': pa / gp}
    except BaseException as ex:
        print('report: no table for', sport, type(ex).__name__)
    return out


def ranks_of(tab):
    att = sorted(tab, key=lambda t: -tab[t]['gf']); de = sorted(tab, key=lambda t: tab[t]['ga'])
    return {t: (att.index(t) + 1, de.index(t) + 1) for t in tab}


def rec(games, home, sport):
    w = sum(g['gf'] > g['ga'] for g in games if g['home'] == home); l = sum(g['gf'] < g['ga'] for g in games if g['home'] == home)
    d = sum(g['gf'] == g['ga'] for g in games if g['home'] == home)
    return f"{w}-{d}-{l}" if sport in P.FOOT else f"{w}-{l}" if not d else f"{w}-{l}-{d}"


def side(sport, t, tab, rk, is_home):
    x = tab.get(t)
    if not x: return None
    g = sched(sport, x['id'])
    return {'n': t, 'pos': x['pos'], 'gp': x['gp'], 'gf': round(x['gf'], 1), 'ga': round(x['ga'], 1), 'ar': rk[t][0], 'dr': rk[t][1], 'vr': rec(g, is_home, sport) if g else ''}


def formrows(sport, t, tab):
    x = tab.get(t)
    if not x: return []
    rows = []
    for g in sched(sport, x['id'])[-5:][::-1]:
        rows.append({'r': 'W' if g['gf'] > g['ga'] else 'L' if g['gf'] < g['ga'] else 'D', 'o': g['opp'], 's': f"{g['gf']}-{g['ga']}", 'v': 'H' if g['home'] else 'A', 'd': g['d']})
    return rows


def meetings(sport, h, a, tab):
    x = tab.get(h)
    if not x: return []
    return [{'r': 'W' if g['gf'] > g['ga'] else 'L' if g['gf'] < g['ga'] else 'D', 'o': a, 's': f"{g['gf']}-{g['ga']}", 'v': 'H' if g['home'] else 'A', 'd': g['d']}
            for g in sched(sport, x['id']) if g['opp'] == a][-3:]


def zone(sport, r, week):
    """what a league position means, in plain words"""
    if sport == 'epl':
        return ('top of the table' if r == 1 else 'in the title race' if r <= 3 else 'on the edge of the Champions League places' if r == 4 else 'chasing the European places' if r <= 8 else 'in mid-table' if r <= 15 else 'in a relegation battle')
    if sport == 'laliga':
        return ('top of the table' if r == 1 else 'in the title race' if r <= 3 else 'on the edge of the Champions League places' if r == 4 else 'chasing the European places' if r <= 8 else 'in mid-table' if r <= 15 else 'in a relegation battle')
    if sport == 'ucl' and week and week <= 8:
        return ('among the top eight, who skip the play-offs' if r <= 8 else 'in the play-off places' if r <= 24 else 'outside the knockout places')
    if sport == 'nba':
        return 'in a top-six playoff spot' if r <= 6 else 'in the play-in places' if r <= 10 else 'outside the playoff picture'
    if sport == 'nfl':
        return 'in a playoff spot' if r <= 7 else 'outside the playoff places'
    return ''


def seed(sport, r):
    return f"{P.ordinal(r)} seed" if sport in ('nba', 'nfl') else f"{P.ordinal(r)}"


def build(f, pos, tab):
    sp, h, a = f['sport'], f['home'], f['away']
    CUT[0] = f['ko'][:10]
    vis = sp in P.VISITOR_FIRST
    first, second = (a, h) if vis else (h, a)
    rv = P.derby(sp, h, a)
    why = []
    if rv: why.append(f"It is {rv}.")
    ph, pa = pos.get(h), pos.get(a)
    lim = 5 if sp in ('epl', 'laliga') else 8 if sp == 'ucl' else 0
    if ph and pa and lim and ph <= lim and pa <= lim: why.append(f"Two sides in the top {'five' if lim == 5 else 'eight'}.")
    if f.get('hype', 0) >= 75: why.append("One of the most anticipated games of the matchday.")
    if f.get('tv'): why.append(f"Live on {f['tv'][0]}.")
    if not why: why.append("Marked as a big game by the numbers, before kick-off.")
    stakes = []
    for t in (first, second):
        r = pos.get(t)
        z = zone(sp, r, f.get('week')) if r else ''
        if z:
            stakes.append(f"{t}, {seed(sp, r)}: {z}.")
    rk = ranks_of(tab) if tab else {}
    n = len(tab)
    fx = []
    for t in (first, second):
        if t in rk:
            ar, dr = rk[t]
            if ar == 1: fx.append(f"{t} have the best attack in the league.")
            elif ar <= 3: fx.append(f"{t} have a top-three attack.")
            if dr == 1: fx.append(f"{t} have the tightest defence in the league.")
            elif dr <= 3: fx.append(f"{t} have a top-three defence.")
    hs, as_ = side(sp, h, tab, rk, True) if rk else None, side(sp, a, tab, rk, False) if rk else None
    out = {'why': why[:3], 'stakes': stakes, 'rv': rv or '', 'fx': fx[:3]}
    if hs and as_:
        out['st'] = {'h': hs, 'a': as_, 'n': n}
        out['fm'] = {'h': formrows(sp, h, tab), 'a': formrows(sp, a, tab), 'm': meetings(sp, h, a, tab)}
    return out


def run(data):
    now = datetime.datetime.now(datetime.timezone.utc)
    pos = {s: positions(s) for s in CODE}
    tabs = {s: table(s) for s in CODE}
    out = {}
    for f in data['fixtures']:
        if f['state'] != 'pre' or f.get('big') != 1 or not f.get('ko') or f['sport'] not in CODE: continue
        if datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) < now - datetime.timedelta(hours=4): continue
        out[f['id']] = build(f, pos[f['sport']], tabs[f['sport']])
    return out


if __name__ == '__main__':
    path = sys.argv[1]
    data = json.load(open(path))
    data['report'] = run(data)
    json.dump(data, open(path, 'w'), ensure_ascii=False, indent=1)
    print('reports', len(data['report']))
