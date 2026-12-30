"""Spoiler-free watch score. Prints only counts of games per level (no per-game figures).
Usage: python3 -I score.py /mnt/project-files/app/data.json [--write]
"""
import json, sys, re, os, datetime, urllib.request, unicodedata
from collections import defaultdict

API = "https://site.api.espn.com/apis/site/v2/sports"
STAND = "https://site.api.espn.com/apis/v2/sports"

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)

def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def team_slug(t):
    for l in t.get("links", []):
        m = re.search(r"/_/(?:name/\w+/|id/\d+/)([a-z0-9-]+)$", l.get("href", ""))
        if m: return m.group(1)
    return slug(t["displayName"])

# ---------- derbies / rivalries (known before kick-off) ----------
LALIGA_DERBIES = [
    {"real-madrid", "atletico-madrid"}, {"real-madrid", "barcelona"}, {"atletico-madrid", "barcelona"},
    {"sevilla", "real-betis"}, {"athletic-club", "real-sociedad"}, {"barcelona", "espanyol"},
    {"valencia", "levante"}, {"valencia", "villarreal"}, {"celta-vigo", "deportivo-la-coruna"},
    {"real-madrid", "rayo-vallecano"}, {"atletico-madrid", "rayo-vallecano"}, {"real-madrid", "getafe"},
    {"athletic-club", "osasuna"}, {"real-sociedad", "osasuna"}, {"athletic-club", "alaves"}, {"real-sociedad", "alaves"},
    {"real-oviedo", "sporting-gijon"}, {"real-betis", "malaga"}, {"sevilla", "malaga"},
]
EPL_DERBIES = [
    {"arsenal", "tottenham-hotspur"}, {"liverpool", "everton"}, {"manchester-united", "manchester-city"},
    {"liverpool", "manchester-united"}, {"chelsea", "arsenal"}, {"chelsea", "tottenham-hotspur"},
    {"newcastle-united", "sunderland"}, {"aston-villa", "birmingham-city"}, {"crystal-palace", "brighton-hove-albion"},
    {"west-ham-united", "tottenham-hotspur"}, {"chelsea", "fulham"}, {"fulham", "brentford"}, {"leeds-united", "manchester-united"},
    {"nottingham-forest", "derby-county"}, {"arsenal", "manchester-united"}, {"liverpool", "manchester-city"},
]
UCL_ELITE = {"real-madrid", "barcelona", "bayern-munich", "manchester-city", "liverpool", "arsenal", "paris-saint-germain",
    "internazionale", "chelsea", "atletico-madrid", "borussia-dortmund", "juventus", "ac-milan", "napoli",
    "bayer-leverkusen", "manchester-united", "tottenham-hotspur", "newcastle-united", "aston-villa"}
# Club prestige: how much pull a club has with fans and the media, known before kick-off.
BIG_A = {"real-madrid", "barcelona", "bayern-munich", "manchester-city", "liverpool", "arsenal", "paris-saint-germain",
    "manchester-united", "chelsea", "internazionale", "juventus", "ac-milan", "atletico-madrid", "tottenham-hotspur"}
BIG_B = {"napoli", "borussia-dortmund", "newcastle-united", "aston-villa", "bayer-leverkusen", "sevilla", "as-roma",
    "benfica", "fc-porto", "sporting-cp", "athletic-club", "real-sociedad", "villarreal", "real-betis", "psv-eindhoven",
    "galatasaray", "lazio", "atalanta", "leeds-united", "everton", "west-ham-united"}
NBA_MARQUEE = {"los-angeles-lakers", "boston-celtics", "golden-state-warriors", "new-york-knicks", "chicago-bulls", "miami-heat"}

def prestige(a, b):
    """0-65. 20 per top club, 8 per second-tier club, +25 when two top clubs meet, +10 for top v second tier."""
    ta = 20 if a in BIG_A else 8 if a in BIG_B else 0
    tb = 20 if b in BIG_A else 8 if b in BIG_B else 0
    p = ta + tb
    if ta == 20 and tb == 20: p += 25
    elif 20 in (ta, tb) and 8 in (ta, tb): p += 10
    return p

SEASON_START = {"laliga": "2026-08-01", "epl": "2026-08-01", "ucl": "2026-09-01"}  # first day to replay for pre-kick-off tables
NBA_START = "2026-10-15"
LEAGUE = {"laliga": ("esp.1", LALIGA_DERBIES), "epl": ("eng.1", EPL_DERBIES), "ucl": ("uefa.champions", [])}

NBA_RIVALS = [
    {"boston-celtics", "los-angeles-lakers"}, {"boston-celtics", "new-york-knicks"}, {"boston-celtics", "philadelphia-76ers"},
    {"los-angeles-lakers", "la-clippers"}, {"chicago-bulls", "detroit-pistons"}, {"new-york-knicks", "brooklyn-nets"},
    {"new-york-knicks", "miami-heat"}, {"golden-state-warriors", "los-angeles-lakers"}, {"golden-state-warriors", "cleveland-cavaliers"},
    {"dallas-mavericks", "san-antonio-spurs"}, {"houston-rockets", "san-antonio-spurs"}, {"indiana-pacers", "new-york-knicks"},
]

def is_pair(a, b, pairs):
    return any({a, b} == p for p in pairs) or any(set(p) <= {a, b} for p in pairs)

# ---------- La Liga ----------
def league_table(code):
    d = get(f"{STAND}/soccer/{code}/standings")
    rows = [e for ch in d.get("children", [d]) for e in ch["standings"]["entries"]]
    out = {}
    for e in rows:
        st = {s["name"]: s.get("value") for s in e["stats"]}
        out[e["team"]["id"]] = int(st.get("rank") or 0)
    return out

# ---------- table-gap upset (ranking known before kick-off) ----------
# A side far above its opponent in the table before kick-off that fails to win raises the drama.
# The size grows with the gap and fades in over the first games of a season, when tables mean little.
def upset_bonus(gap_frac, played, higher_won, higher_lost, loss_pts=80, draw_pts=60, floor=0.15):
    """gap_frac: 0-1 size of the table gap before kick-off. Returns extra drama points (0 when the higher side won)."""
    if higher_won or gap_frac < floor: return 0
    w = min(1.0, played / 10)
    return min((loss_pts if higher_lost else draw_pts) * gap_frac ** .5 * w, 60)  # concave, so a mid-table gap still counts

def replay_soccer(code, start, end):
    """Table state just before each finished game, rebuilt from earlier games in the season (nothing is saved).
    Returns {event id: (rank home, rank away, games home, games away, teams ranked)}."""
    from concurrent.futures import ThreadPoolExecutor
    d0, d1 = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    days = [(d0 + datetime.timedelta(n)).strftime("%Y%m%d") for n in range((d1 - d0).days + 1)]
    def day(x):
        for _ in range(3):
            try: return get(f"{API}/soccer/{code}/scoreboard?dates={x}").get("events", [])
            except Exception: pass
        return []
    with ThreadPoolExecutor(8) as ex: evs = [e for r in ex.map(day, days) for e in r]
    seen, uniq = set(), []
    for e in sorted(evs, key=lambda e: e["date"]):
        if e["id"] not in seen: seen.add(e["id"]); uniq.append(e)
    pts, gp, gd = defaultdict(int), defaultdict(int), defaultdict(int)
    out = {}
    def rank():
        order = sorted(gp, key=lambda t: (-pts[t] / gp[t], -gd[t] / gp[t]))
        return {t: i + 1 for i, t in enumerate(order)}
    for e in uniq:
        comp = e["competitions"][0]; cs = comp["competitors"]
        if len(cs) != 2 or not e["status"]["type"].get("completed"): continue
        h, a = sorted(cs, key=lambda c: c["homeAway"] != "home")
        hid, aid = h["team"]["id"], a["team"]["id"]
        r = rank()
        out[e["id"]] = (r.get(hid), r.get(aid), gp[hid], gp[aid], len(r))
        try: sh, sa = int(h["score"]), int(a["score"])
        except (KeyError, ValueError): continue
        for t, f, ag in ((hid, sh, sa), (aid, sa, sh)):
            gp[t] += 1; gd[t] += f - ag
            pts[t] += 3 if f > ag else 1 if f == ag else 0
    return out

def replay_nba(start, end):
    """Win share of both sides just before each finished game, rebuilt from earlier games (nothing is saved).
    Returns {event id: (share home, share away, games home, games away)}."""
    from concurrent.futures import ThreadPoolExecutor
    d0, d1 = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    days = [(d0 + datetime.timedelta(n)).strftime("%Y%m%d") for n in range((d1 - d0).days + 1)]
    def day(x):
        for _ in range(3):
            try: return get(f"{API}/basketball/nba/scoreboard?dates={x}").get("events", [])
            except Exception: pass
        return []
    with ThreadPoolExecutor(8) as ex: evs = [e for r in ex.map(day, days) for e in r]
    w, g, out, seen = defaultdict(int), defaultdict(int), {}, set()
    for e in sorted(evs, key=lambda e: e["date"]):
        if e["id"] in seen or not e["status"]["type"].get("completed"): continue
        seen.add(e["id"])
        cs = e["competitions"][0]["competitors"]
        if len(cs) != 2: continue
        h, a = sorted(cs, key=lambda c: c["homeAway"] != "home")
        hid, aid = h["team"]["id"], a["team"]["id"]
        out[e["id"]] = (w[hid] / g[hid] if g[hid] else .5, w[aid] / g[aid] if g[aid] else .5, g[hid], g[aid])
        for c in (h, a):
            t = c["team"]["id"]; g[t] += 1; w[t] += 1 if c.get("winner") else 0
    return out

def soccer_score(comp, table, sport, snap=None):
    h, a = sorted(comp["competitors"], key=lambda c: c["homeAway"] != "home")
    hs, as_ = team_slug(h["team"]), team_slug(a["team"])
    rh, ra = table.get(h["id"], 10), table.get(a["id"], 10)
    n = max(len(table), 20)
    # stakes
    st = 0
    top = lambda r: r <= 6
    bottom = lambda r: r >= n - 4
    if sport == "ucl":
        top = lambda r: r <= 8
        bottom = lambda r: 20 <= r <= 28  # play-off bubble
        eh, ea = hs in UCL_ELITE, as_ in UCL_ELITE
        if eh and ea: st += 50
        elif eh or ea: st += 10
    if top(rh) and top(ra): st += 55 if sport != "ucl" else 20
    elif top(rh) or top(ra): st += 15 if sport != "ucl" else 5
    if bottom(rh) and bottom(ra): st += 30 if sport != "ucl" else 15
    if is_pair(hs, as_, LEAGUE[sport][1]): st += 45
    if abs(rh - ra) <= 3: st += 15
    if min(rh, ra) <= 2: st += 10
    st += prestige(hs, as_)
    if comp.get("geoBroadcasts") or comp.get("broadcasts"): st += 5
    st = min(st, 100)
    # drama
    goals = []
    reds = pens = 0
    for d in comp.get("details", []):
        clk = d.get("clock", {}).get("displayValue", "0'")
        mins = sum(int(x) for x in re.findall(r"\d+", clk))
        if d.get("scoringPlay") and not d.get("shootout"):
            goals.append((mins, d["team"]["id"]))
        if d.get("redCard"): reds += 1
        if d.get("penaltyKick"): pens += 1
    goals.sort()
    g = {h["id"]: 0, a["id"]: 0}
    leader, changes, late, late_swing = None, 0, 0, 0
    for mins, tid in goals:
        g[tid] = g.get(tid, 0) + 1
        diff = g[h["id"]] - g[a["id"]]
        new = "h" if diff > 0 else "a" if diff < 0 else "d"
        if leader is not None and new != leader: changes += 1
        if mins >= 75:
            late += 1
            if new != leader: late_swing += 1
        leader = new
    total = len(goals)
    margin = abs(g[h["id"]] - g[a["id"]])
    dr = min(total * 14, 85) + late * 10 + late_swing * 12 + changes * 8 + reds * 8 + pens * 4
    if margin <= 1 and total > 0: dr += 15
    if margin >= 4: dr -= 8
    if min(g[h['id']], g[a['id']]) >= 1 and total >= 3: dr += 8  # both sides scoring
    if total == 0: dr -= 10
    # upset: a side far above the other in the table before kick-off draws or loses
    hw = h.get("winner"); aw = a.get("winner")
    if snap and snap[0] and snap[1]:
        rh0, ra0, gh, ga, nt = snap
        if sport != "ucl" or max(gh, ga) <= 8:
            hi_is_home = rh0 < ra0
            hi_won = hw if hi_is_home else aw
            lo_won = aw if hi_is_home else hw
            gap = abs(rh0 - ra0) / max(nt - 1, 1)
            dr += upset_bonus(gap, min(gh, ga), hi_won, bool(lo_won), floor=0.15 if sport != "ucl" else 0.2)
    return st, max(0, dr)

# ---------- NBA ----------
def nba_score(ev, stakes_only=False, snap=None):
    comp = ev["competitions"][0]
    h, a = sorted(comp["competitors"], key=lambda c: c["homeAway"] != "home")
    hs, as_ = team_slug(h["team"]), team_slug(a["team"])
    def pct(c):
        for r in c.get("records", []):
            if r.get("type") == "total":
                w, l = map(int, r["summary"].split("-")[:2]); return w / max(w + l, 1)
        return 0.5
    ph, pa = pct(h), pct(a)
    st = 0
    if ph >= .6 and pa >= .6: st += 50
    elif ph >= .6 or pa >= .6: st += 15
    if ph >= .5 and pa >= .5: st += 15
    nat = [b for b in comp.get("geoBroadcasts", []) if b.get("market", {}).get("type") == "National"]
    if any(b["media"]["shortName"] not in ("NBA TV", "NBA League Pass") for b in nat): st += 30
    if is_pair(hs, as_, NBA_RIVALS): st += 20
    if hs in NBA_MARQUEE: st += 8
    if as_ in NBA_MARQUEE: st += 8
    st = min(st, 100)
    if stakes_only: return st, 0

    s = get(f"{API}/basketball/nba/summary?event={ev['id']}")
    plays = s.get("plays", [])
    lead, changes, maxdef_h, maxdef_a, close_late = 0, 0, 0, 0, False
    last_per = 4
    for p in plays:
        hsc, asc = p.get("homeScore", 0), p.get("awayScore", 0)
        diff = hsc - asc
        sign = (diff > 0) - (diff < 0)
        if sign != 0 and lead != 0 and sign != lead: changes += 1
        if sign != 0: lead = sign
        maxdef_h = max(maxdef_h, -diff); maxdef_a = max(maxdef_a, diff)
        per = p.get("period", {}).get("number", 1); last_per = max(last_per, per)
        clk = p.get("clock", {}).get("displayValue", "12:00")
        try:
            mm, ss = (clk.split(":") + ["0"])[:2]; secs = int(mm) * 60 + float(ss)
        except ValueError:
            secs = 99
        if per >= 4 and secs <= 120 and abs(diff) <= 5: close_late = True
    fh, fa = int(h["score"]), int(a["score"])
    margin = abs(fh - fa)
    winner_def = maxdef_h if fh > fa else maxdef_a
    ot = max(0, last_per - 4)
    top_pts = 0
    for t in s.get("boxscore", {}).get("players", []):
        for grp in t.get("statistics", []):
            keys = grp.get("keys") or grp.get("names") or []
            if "points" in keys:
                i = keys.index("points")
                for ath in grp.get("athletes", []):
                    try: top_pts = max(top_pts, int(ath["stats"][i]))
                    except (ValueError, IndexError): pass
    dr = 0
    dr += 30 if margin <= 3 else 20 if margin <= 6 else 10 if margin <= 10 else 0
    if close_late: dr += 25
    dr += ot * 25
    dr += min(changes * 1.5, 25)
    dr += 20 if winner_def >= 15 else 10 if winner_def >= 10 else 0
    if top_pts >= 40: dr += 10
    if margin > 20: dr -= 15
    if snap:
        ph0, gh0, pa0, ga0 = snap
        diff = abs(ph0 - pa0)
        hi_won = (fh > fa) == (ph0 >= pa0)
        dr += upset_bonus(diff, min(gh0, ga0), hi_won, not hi_won, loss_pts=40, draw_pts=0, floor=0.35)
    return st, max(0, dr)

# ---------- NFL ----------
NFL_DIV = [{"bills","dolphins","patriots","jets"}, {"ravens","bengals","browns","steelers"}, {"texans","colts","jaguars","titans"},
           {"broncos","chiefs","raiders","chargers"}, {"cowboys","giants","eagles","commanders"}, {"bears","lions","packers","vikings"},
           {"falcons","panthers","saints","buccaneers"}, {"cardinals","rams","49ers","seahawks"}]
NFL_MARQUEE = {"cowboys", "chiefs", "packers", "patriots", "49ers", "steelers", "eagles"}  # pull with fans, known before kick-off
NFL_PRIME = {"NBC", "ESPN", "ABC", "Prime Video", "Amazon Prime Video", "Netflix", "NFL Network", "ESPN2"}

def nfl_score(ev, rec, wk=None):
    comp = ev["competitions"][0]
    h, a = sorted(comp["competitors"], key=lambda c: c["homeAway"] != "home")
    hn, an = h["team"]["displayName"].split()[-1].lower(), a["team"]["displayName"].split()[-1].lower()
    def pct(c):
        r = rec.get(c["team"]["displayName"])
        if not r: return 0.5
        w, l = (int(x) for x in r.split("-")[:2]); return w / max(w + l, 1)
    ph, pa = pct(h), pct(a)
    wk = wk or ev.get("week", {}).get("number", 1)
    st = 0
    if wk > 18: st += 50  # a playoff game: everything is at stake
    if ph >= .6 and pa >= .6: st += 50
    elif ph >= .6 or pa >= .6: st += 15
    if wk >= 12 and ph >= .5 and pa >= .5: st += 15  # both in the playoff race late on
    if any(hn in d and an in d for d in NFL_DIV): st += 25
    if hn in NFL_MARQUEE: st += 8
    if an in NFL_MARQUEE: st += 8
    names = {n for b in comp.get("broadcasts", []) for n in b.get("names", [])}
    if names & NFL_PRIME: st += 20
    st = min(st, 100)

    s = get(f"{API}/football/nfl/summary?event={ev['id']}")
    lead, changes, late_swing, ot = 0, 0, False, False
    fh = fa = 0
    for p in s.get("scoringPlays", []):
        fh, fa = p.get("homeScore", fh), p.get("awayScore", fa)
        diff = fh - fa; sign = (diff > 0) - (diff < 0)
        per = p.get("period", {}).get("number", 1)
        ot = ot or per > 4
        if sign != lead and sign != 0 and lead != 0:
            changes += 1
            try: mm, ss = (p["clock"]["displayValue"].split(":") + ["0"])[:2]; secs = int(mm) * 60 + float(ss)
            except (KeyError, ValueError): secs = 999
            if per == 4 and secs <= 120: late_swing = True
        if sign != 0: lead = sign
    # biggest deficit the eventual winner faced
    hf, af = int(h["score"]), int(a["score"]); margin = abs(hf - af)
    dh = da = 0
    for p in s.get("scoringPlays", []):
        d = p.get("homeScore", 0) - p.get("awayScore", 0); dh = max(dh, -d); da = max(da, d)
    comeback = dh if hf > af else da if af > hf else max(dh, da)
    total = hf + af
    dr = 30 if margin <= 3 else 20 if margin <= 7 else 10 if margin <= 10 else 0
    if late_swing: dr += 25
    if ot: dr += 25
    dr += min(changes * 5, 25)
    dr += 20 if comeback >= 14 else 10 if comeback >= 10 else 0
    dr += 10 if total >= 60 else 5 if total >= 50 else 0
    if margin >= 24: dr -= 15
    # upset: the side with the clearly better record before the week loses (needs a few games played)
    played = lambda c: sum(int(x) for x in (rec.get(c["team"]["displayName"]) or "0-0").split("-"))
    if abs(ph - pa) >= .2 and wk <= 18 and min(played(h), played(a)) >= 3:
        hi_won = (hf > af) == (ph > pa)
        dr += upset_bonus(abs(ph - pa), min(played(h), played(a)), hi_won, not hi_won and hf != af, loss_pts=50, draw_pts=0, floor=0.2)
    return st, max(0, dr)

# Five levels: 5 💎 Don't miss (9.0-10), 4 🔥 Must watch (8.0-8.9), 3 🍿 Worth a watch (6.0-7.9),
# 2 🙂 Casual watch (4.0-5.9), 1 😴 Skip (2.0-3.9). Share of games, best first: 8%, 12%, 30%, 30%, 20%.
RANGE = {5: (9.0, 10.0), 4: (8.0, 8.9), 3: (6.0, 7.9), 2: (4.0, 5.9), 1: (2.0, 3.9)}
SHARE = [(5, .08), (4, .12), (3, .30), (2, .30), (1, .20)]

def band(items):
    """items: list of (id, total, stakes) for one league. Ranked best first into five levels.
    High-stakes games (stakes >= 60) never go below level 2. Score spread by rank inside the level's range."""
    order = sorted(items, key=lambda x: -x[1])
    n = len(order); out = {}
    cuts, acc = [], 0.0
    for lvl, sh in SHARE:
        acc += sh; cuts.append((lvl, round(acc * n)))
    for i, (fid, tot, st) in enumerate(order):
        lvl = next(l for l, c in cuts if i < c) if i < cuts[-1][1] else 1
        if st >= 60 and lvl < 2: lvl = 2
        out[fid] = [lvl, None]
    for lvl, (lo, hi) in RANGE.items():
        ids = [fid for fid, _, _ in order if out[fid][0] == lvl]
        k = len(ids)
        for j, fid in enumerate(ids):
            out[fid][1] = round(lo + (hi - lo) * .75, 1) if k == 1 else round(hi - (hi - lo) * j / (k - 1), 1)
    return {fid: tuple(v) for fid, v in out.items()}

def main():
    path = sys.argv[1]; write = "--write" in sys.argv
    data = json.load(open(path))
    done = [f for f in data["fixtures"] if f["state"] == "done"]
    res = {}
    only = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--sports=")), None)
    if only: done = [f for f in done if f["sport"] in only]
    for sport, (code, _) in LEAGUE.items():
        lal = [f for f in done if f["sport"] == sport]
        if not lal: continue
        table = league_table(code)
        dmax = max(f["date"] for f in lal)
        try: snaps = replay_soccer(code, SEASON_START[sport], dmax)
        except Exception: snaps = {}
        for date in sorted({f["date"] for f in lal}):
            sb = get(f"{API}/soccer/{code}/scoreboard?dates={date.replace('-', '')}")
            for ev in sb.get("events", []):
                comp = ev["competitions"][0]
                h = next(c for c in comp["competitors"] if c["homeAway"] == "home")
                fid = f"{sport}-{date}-{team_slug(h['team'])}"
                if any(f["id"] == fid for f in lal):
                    res[fid] = soccer_score(comp, table, sport, snaps.get(ev['id']))
    nba = [f for f in done if f["sport"] == "nba"]
    try: nsnaps = replay_nba(NBA_START, max(f["date"] for f in nba)) if nba else {}
    except Exception: nsnaps = {}
    for date in sorted({f["date"] for f in nba}):
        sb = get(f"{API}/basketball/nba/scoreboard?dates={date.replace('-', '')}")
        for ev in sb.get("events", []):
            h = next(c for c in ev["competitions"][0]["competitors"] if c["homeAway"] == "home")
            fid = f"nba-{date}-{team_slug(h['team'])}"
            if any(f["id"] == fid for f in nba):
                res[fid] = nba_score(ev, snap=nsnaps.get(ev['id']))
    nfl = [f for f in done if f["sport"] == "nfl"]
    if nfl:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import nfl as N
        for wk in sorted({f["week"] for f in nfl}):
            rec = N.records_before(wk) or {}
            for ev in N.week_events(wk) or []:
                h = next(c for c in ev["competitions"][0]["competitors"] if c["homeAway"] == "home")
                fid = f"nfl-{datetime.datetime.fromisoformat(ev['date'].replace('Z', '+00:00')).astimezone(N.ET).date().isoformat()}-{team_slug(h['team'])}"
                if any(f["id"] == fid for f in nfl): res[fid] = nfl_score(ev, rec, wk)
    ratings = {}
    for sport in ("laliga", "epl", "ucl", "nba", "nfl"):
        lg = {fid: v for fid, v in res.items() if fid.startswith(sport)}
        ds = sorted(d for _, d in lg.values())
        # Drama as a percentile within the league (0-100): no ceiling, so top games do not tie.
        pct = lambda d: 100.0 * (sum(1 for x in ds if x < d) + .5 * sum(1 for x in ds if x == d)) / len(ds)
        items = [(fid, .4 * s + .6 * pct(d), s) for fid, (s, d) in lg.items()]
        ratings.update(band(items))
    counts = defaultdict(int)
    for f in done:
        r, sc = ratings.get(f["id"], (None, None))
        counts[r] += 1
        if write and r: f["rating"] = r; f["score"] = sc
    print("rated games by level:", dict(sorted(counts.items(), key=lambda kv: str(kv[0]))))  # counts only, no per-game figures
    if write:
        json.dump(data, open(path, "w"), ensure_ascii=False, indent=1)
        print("written")

if __name__ == "__main__":
    main()
