"""Spoiler-free matchday preview text for every upcoming matchday. Usage: python3 -I tools/preview.py data.json
Writes data['preview'] = {"sport:week": [up to 4 short lines]}. Uses only what is known before kick-off:
fixtures, the big game mark, the hype number, league positions (football only) and a small list of derbies.
It never reads a score, a form string or a head-to-head result. The page shows a preview only between matchdays
(48 hours after the last matchday and until the first kick-off), so this file only writes the text.
Order of games (Kazim, 25 Dec): top five v top five, then derbies, then hype. At most 2 games, at most 4 lines."""
import json, sys, os, re, datetime, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

UK = zoneinfo.ZoneInfo('Europe/London')
FOOT = {'laliga': 'esp.1', 'epl': 'eng.1', 'ucl': 'uefa.champions'}
ICON = {'laliga': '⚽', 'epl': '⚽', 'ucl': '⚽', 'nba': '🏀', 'nfl': '🏈', 'f1': '🏎️'}
LABEL = {'laliga': 'Matchday', 'epl': 'Matchweek', 'ucl': 'Matchday', 'nfl': 'Week', 'nba': 'Week'}
NBA_W0 = datetime.date(2026, 10, 19)
VISITOR_FIRST = {'nba', 'nfl'}  # US style: the visiting team is named first
DERBIES = {  # pairs of clubs, plus how to describe the game; kept by hand because ESPN does not label derbies
    'laliga': [('Espanyol', 'Barcelona', 'the Barcelona derby'), ('Real Madrid', 'Atlético Madrid', 'the Madrid derby'),
               ('Real Madrid', 'Barcelona', 'El Clásico'), ('Sevilla', 'Real Betis', 'the Seville derby'),
               ('Athletic Club', 'Real Sociedad', 'the Basque derby'), ('Valencia', 'Levante', 'the Valencia derby'),
               ('Celta Vigo', 'Deportivo', 'the Galician derby'), ('Rayo Vallecano', 'Atlético Madrid', 'a Madrid derby'),
               ('Rayo Vallecano', 'Real Madrid', 'a Madrid derby'), ('Getafe', 'Real Madrid', 'a Madrid derby'),
               ('Getafe', 'Atlético Madrid', 'a Madrid derby'), ('Villarreal', 'Valencia', 'a Valencian derby'),
               ('Málaga', 'Sevilla', 'an Andalusian derby'), ('Racing Santander', 'Athletic Club', 'a northern derby')],
    'epl': [('Liverpool', 'Everton', 'the Merseyside derby'), ('Manchester United', 'Manchester City', 'the Manchester derby'),
            ('Arsenal', 'Tottenham Hotspur', 'the North London derby'), ('Newcastle United', 'Sunderland', 'the Tyne-Wear derby'),
            ('Crystal Palace', 'Brighton & Hove Albion', 'the M23 derby'), ('Chelsea', 'Tottenham Hotspur', 'a London derby'),
            ('Arsenal', 'Chelsea', 'a London derby'), ('Liverpool', 'Manchester United', 'a famous rivalry'), ('Fulham', 'Brentford', 'a West London derby'), ('Chelsea', 'Fulham', 'a West London derby')],
    'ucl': [('Real Madrid', 'Barcelona', 'El Clásico'), ('Real Madrid', 'Atlético Madrid', 'the Madrid derby'),
            ('Internazionale', 'AS Roma', 'a big Italian night'), ('Arsenal', 'Liverpool', 'an English heavyweight clash'),
            ('Manchester City', 'Liverpool', 'an English heavyweight clash'), ('Manchester United', 'Manchester City', 'the Manchester derby'),
            ('Bayern Munich', 'Borussia Dortmund', 'Der Klassiker')],
    'nba': [('Los Angeles Lakers', 'LA Clippers', 'the LA derby'), ('Los Angeles Lakers', 'Boston Celtics', 'a historic rivalry'),
            ('New York Knicks', 'Brooklyn Nets', 'the New York derby'), ('New York Knicks', 'Boston Celtics', 'a classic rivalry'),
            ('Golden State Warriors', 'Los Angeles Lakers', 'a California rivalry'), ('Miami Heat', 'Boston Celtics', 'a playoff rivalry')],
    'nfl': [('Dallas Cowboys', 'Philadelphia Eagles', 'a divisional rivalry'), ('Green Bay Packers', 'Chicago Bears', 'a historic rivalry'),
            ('Pittsburgh Steelers', 'Baltimore Ravens', 'a divisional rivalry'), ('Kansas City Chiefs', 'Las Vegas Raiders', 'a divisional rivalry'),
            ('New York Giants', 'Philadelphia Eagles', 'a divisional rivalry'), ('San Francisco 49ers', 'Seattle Seahawks', 'a divisional rivalry'),
            ('Dallas Cowboys', 'Washington Commanders', 'a divisional rivalry'), ('New York Giants', 'Dallas Cowboys', 'a divisional rivalry')],
}


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def uk(ko):
    return datetime.datetime.fromisoformat(ko.replace('Z', '+00:00')).astimezone(UK)


def clock(t):
    h = t.hour % 12 or 12
    return f"{h}{'am' if t.hour < 12 else 'pm'}" if t.minute == 0 else f"{h}:{t.minute:02d}{'am' if t.hour < 12 else 'pm'}"


def day_long(t):
    return f"{t.strftime('%A')} {t.day} {t.strftime('%B')}"


def ranks(sport):
    """team name -> league position, football only; empty if ESPN cannot be reached"""
    if sport not in FOOT:
        return {}
    try:
        import score as S
        d = S.get(f"{S.STAND}/soccer/{FOOT[sport]}/standings")
        out = {}
        for ch in d.get('children', [d]):
            for e in ch['standings']['entries']:
                st = {s['name']: s.get('value') for s in e['stats']}
                if st.get('rank') is not None:
                    out[e['team']['displayName']] = int(st['rank'])
        return out
    except BaseException as e:
        print('preview: no standings for', sport, type(e).__name__)
        return {}


def derby(sport, a, b):
    for x, y, tag in DERBIES.get(sport, []):
        if {x, y} == {a, b}:
            return tag
    return ''


def nfl_strength(f):  # both records read from the pre-game line of the story: "Records before kick-off: A 4-10 and B 5-9"
    p = [(int(w), int(l)) for w, l in re.findall(r'(\d+)-(\d+)', f.get('story', ''))[:2]]
    return sum(w / max(w + l, 1) for w, l in p) * 50 if len(p) == 2 else 0


def hype(f):
    return f.get('hype', nfl_strength(f)) + (30 if f.get('big') else 0)


def wk_of(f):
    if f['sport'] == 'nba':
        return (datetime.date.fromisoformat(uk(f['ko']).date().isoformat() if f.get('ko') else f['date']) - NBA_W0).days // 7 + 1
    return f.get('week')


def name_game(f, pos):
    a, h = f['away'], f['home']
    tag = lambda t: f"{t} ({ordinal(pos[t])})" if t in pos else t
    return f"{tag(a)} at {tag(h)}" if f['sport'] in VISITOR_FIRST else f"{tag(h)} v {tag(a)}"


def when(f):
    t = uk(f['ko'])
    return f"{t.strftime('%A')} {clock(t)}"


def football_like(sport, label, games, pos):
    def key(f):
        both5 = pos.get(f['home'], 99) <= 5 and pos.get(f['away'], 99) <= 5
        return (0 if both5 else 1 if derby(sport, f['home'], f['away']) else 2, -hype(f), f['ko'])
    top = sorted(games, key=key)[:2]
    first = uk(min(g['ko'] for g in games))
    lines = [f"{ICON[sport]} {label} starts {day_long(first)}."]
    lead = ''
    for i, f in enumerate(top):
        k = key(f)[0]
        note = 'a top five clash' if k == 0 else derby(sport, f['home'], f['away']) if k == 1 else ''
        s = name_game(f, pos) + (f", {note}" if note else '') + f", {when(f)}."
        lines.append(('🔥 ' if i == 0 else '⭐ Also: ') + s)
    top_team = next((t for t, r in pos.items() if r == 1), None)
    playing = {t for f in top for t in (f['home'], f['away'])}
    lines.append(f"🏆 {top_team} lead the table." if top_team and top_team in playing else '📺 Highlights land after full time.')
    return lines[:4]


def f1_lines(games):
    gp = games[0]['home']
    m = re.match(r'Round (\d+) of (\d+)\. ([^.]+)\.', games[0].get('story', ''))
    first = uk(min(g['ko'] for g in games))
    lines = [f"🏎️ {gp} weekend starts {day_long(first)}."]
    if m:
        lines.append(f"📍 Round {m.group(1)} of {m.group(2)}, {m.group(3)}.")
    race = next((g for g in games if g['away'].lower() == 'race'), None)
    if race:
        lines.append(f"🏁 Race: {when(race)}.")
    lines.append('📺 Highlights land after the chequered flag.')
    return lines[:4]


def run(data):
    now = datetime.datetime.now(datetime.timezone.utc)
    groups, started = {}, set()
    for f in data['fixtures']:
        if f['state'] != 'pre' and f['sport'] in ICON and f.get('ko') and wk_of(f) is not None:
            started.add((f['sport'], wk_of(f)))
    for f in data['fixtures']:
        if f['state'] != 'pre' or not f.get('ko') or f['sport'] not in ICON:
            continue
        w = wk_of(f)
        if w is not None:
            groups.setdefault((f['sport'], w), []).append(f)
    pos = {s: ranks(s) for s in FOOT}
    out, seen = {}, {}
    last = {}
    for f in data['fixtures']:
        if f['sport'] in ICON and f.get('ko') and wk_of(f) is not None:
            g = last.setdefault((f['sport'], wk_of(f)), [0, True])
            g[0] = max(g[0], datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')).timestamp()); g[1] &= f['state'] != 'pre'
    for key, v in data.get('preview', {}).items():  # a matchday that has started keeps the text it had (positions stay frozen), until 3 days after its last game
        s_, w_ = key.split(':'); g = last.get((s_, int(w_)))
        if g and (s_, int(w_)) in started and not (g[1] and g[0] < now.timestamp() - 3 * 86400):
            out[key] = v
    for (s, w), g in sorted(groups.items(), key=lambda kv: min(x['ko'] for x in kv[1])):
        t0 = datetime.datetime.fromisoformat(min(x['ko'] for x in g).replace('Z', '+00:00'))
        if (s, w) in started or t0 <= now or seen.get(s, 0) >= 2:  # the next two matchdays of each sport, however far away
            continue
        seen[s] = seen.get(s, 0) + 1
        if s == 'f1':
            out[f'{s}:{w}'] = f1_lines(g)
            continue
        lab = f"{LABEL[s]} {w}"
        p = pos.get(s, {}) if not (s == 'ucl' and w > 8) else {}  # league phase positions only
        out[f'{s}:{w}'] = football_like(s, lab, g, p)
    return out


if __name__ == '__main__':
    path = sys.argv[1]
    data = json.load(open(path))
    pv = run(data)
    data['preview'] = pv
    with open(path, 'w') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print('previews', len(pv))
