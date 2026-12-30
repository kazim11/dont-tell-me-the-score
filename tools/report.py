"""Spoiler-free pre-game report for every upcoming big game. Usage: python3 -I tools/report.py data.json
Writes data['report'] = {fixture id: {"why": [...], "stakes": [...], "rv": "derby text or empty"}}.
Uses only what is known before kick-off: the big mark, hype rank, TV, a hand-kept derby list and league positions.
It never reads or writes a score, points, a form string, a head-to-head result or an injury list.
Form is left out on purpose: it would show earlier results the viewer may not have watched."""
import json, sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preview as P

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


def build(f, pos, rank_of_hype):
    sp, h, a = f['sport'], f['home'], f['away']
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
    return {'why': why[:3], 'stakes': stakes, 'rv': rv or ''}


def run(data):
    now = datetime.datetime.now(datetime.timezone.utc)
    pos = {s: positions(s) for s in CODE}
    out = {}
    for f in data['fixtures']:
        if f['state'] != 'pre' or f.get('big') != 1 or not f.get('ko') or f['sport'] not in CODE: continue
        if datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) < now - datetime.timedelta(hours=4): continue
        out[f['id']] = build(f, pos[f['sport']], None)
    return out


if __name__ == '__main__':
    path = sys.argv[1]
    data = json.load(open(path))
    data['report'] = run(data)
    json.dump(data, open(path, 'w'), ensure_ascii=False, indent=1)
    print('reports', len(data['report']))
