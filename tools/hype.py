"""Spoiler-free 'big game' mark for games not yet played or in progress. Usage: python3 -I tools/hype.py data.json
Uses only information known before kick-off: league table, recent form string, goals for and against per game,
derbies, club prestige, national TV (the stakes number from score.py). Never reads a score, clock or event.
Sets fixture field big=1 on roughly the top 12% of the next 14 days of games per league, at most 2 per matchweek.
Prints counts only."""
import json, sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score as S

SHARE, CAP, WINDOW_DAYS, MIN_STAKES = .12, 2, 60, 50
SHARE_DAYS = 14  # the 12% share is judged over the next 14 days; every later matchweek in the window still gets one (Kazim 21 Dec)
FOOT = {"laliga": "esp.1", "epl": "eng.1", "ucl": "uefa.champions"}

def pct(v):
    n = len(v)
    return [100.0 * (sum(1 for y in v if y < x) + .5 * sum(1 for y in v if y == x)) / n for x in v]

def stands(code):
    d = S.get(f"{S.STAND}/soccer/{code}/standings")
    return {e["team"]["id"]: {s["name"]: s.get("value") for s in e["stats"]}
            for ch in d.get("children", [d]) for e in ch["standings"]["entries"]}

def form_ppg(c):
    f = c.get("form") or ""
    return sum({"W": 3, "D": 1}.get(ch, 0) for ch in f) / max(len(f), 1)

def day(s): return datetime.date.fromisoformat(s)

def grp(f):
    """The matchday a game belongs to: its week number, for the NBA its UK game day (the day bar on the page), else the Monday to Sunday week."""
    if f["sport"] == "nba" and f.get("ko"):
        from zoneinfo import ZoneInfo
        return datetime.datetime.fromisoformat(f["ko"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/London")).date().isoformat()
    return f.get("week") or day(f["date"]).isocalendar()[:2]

def candidates(data, today):
    end = today + datetime.timedelta(days=WINDOW_DAYS)
    out = {}
    for f in data["fixtures"]:
        if f["sport"] == "f1": continue  # Formula 1 big marks are set by f1.py (opener, finale, marquee circuits)
        if f["state"] == "pre" and not f.get("vid") and today - datetime.timedelta(days=1) <= day(f["date"]) <= end:
            out.setdefault(f["sport"], []).append(f)
    return out

def football(sport, fx, today):
    code = FOOT[sport]; table = S.league_table(code); st = stands(code)
    events = []
    for date in sorted({f['date'] for f in fx}):
        events += S.get(f"{S.API}/soccer/{code}/scoreboard?dates={date.replace('-', '')}").get('events', [])
    by = {}
    for f in fx: by.setdefault(f["id"].split("-", 4)[4], []).append(f)
    rows = []
    for ev in events:
        comp = ev["competitions"][0]
        h, a = sorted(comp["competitors"], key=lambda c: c["homeAway"] != "home")
        d = datetime.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).date()
        f = next((x for x in by.get(S.team_slug(h["team"]), []) if abs((day(x["date"]) - d).days) <= 1), None)
        sh, sa = st.get(h["id"]), st.get(a["id"])
        if not f or not sh or not sa: continue
        stakes, _ = S.soccer_score(dict(comp, details=[]), table, sport)
        g = lambda s: (s["pointsFor"] + s["pointsAgainst"]) / max(s["gamesPlayed"], 1)
        rows.append((f, stakes, g(sh) + g(sa), form_ppg(h) + form_ppg(a)))
    return rows

HY = {}  # fixture id -> hype number 0-100, used only to rank games not yet played

def pick(rows):
    """rows: (fixture, stakes, goal expectancy, form). Returns ids marked big."""
    if not rows: return set()
    G, F = pct([r[2] for r in rows]), pct([r[3] for r in rows])
    H = [(.5 * r[1] + .35 * g + .15 * f, r[0], r[1]) for r, g, f in zip(rows, G, F)]
    H.sort(key=lambda x: -x[0])
    for h, f, _ in H: HY[f["id"]] = round(h)
    near = [x for x in H if day(x[1]["date"]) <= datetime.date.today() + datetime.timedelta(days=SHARE_DAYS)]
    n = max(1, round(len(near) * SHARE)); per = {}; out = set()
    wk = grp
    for h, f, stakes in near:
        if len(out) >= n: break
        if stakes < MIN_STAKES: continue
        k = wk(f)
        if per.get(k, 0) >= CAP: continue
        per[k] = per.get(k, 0) + 1; out.add(f["id"])
    for h, f, stakes in H:  # at least one per matchweek: the highest-rated game of any week still without one
        k = wk(f)
        if per.get(k, 0) == 0: per[k] = 1; out.add(f["id"])
    return out

def stakes_only(sport, fx):
    """NBA and NFL: stakes only (records, rivalries, marquee teams, national TV, playoffs)."""
    rows = []
    if sport == "nba":
        for date in sorted({f["date"] for f in fx}):
            for ev in S.get(f"{S.API}/basketball/nba/scoreboard?dates={date.replace('-', '')}").get("events", []):
                h = next(c for c in ev["competitions"][0]["competitors"] if c["homeAway"] == "home")
                f = next((x for x in fx if x["id"] == f"nba-{date}-{S.team_slug(h['team'])}"), None)
                if f: rows.append((f, S.nba_score(ev, stakes_only=True)[0], 0, 0))
    return rows

def nfl_rows(fx):
    """NFL: stakes from the records printed in the story (taken before kick-off) and the TV slot. No network."""
    import re
    rows = []
    for f in fx:
        r = [int(a) / max(int(a) + int(b), 1) for a, b in re.findall(r"(\d+)-(\d+)(?:-\d+)?", f.get("story", ""))][:2]
        st = 0
        if len(r) == 2:
            if min(r) >= .6: st += 50
            elif max(r) >= .6: st += 15
            if (f.get("week") or 0) >= 12 and min(r) >= .5: st += 15
        if (f.get("week") or 0) > 18: st += 50
        if any("Main Event" in t or "Prime" in t for t in f.get("tv", [])): st += 20
        rows.append((f, min(st, 100), 0, 0))
    return rows

def ensure_each(data, cand, big):
    """Every matchday (NFL week, NBA week, football matchday) that has not started gets at least one big game,
    even if the table or scoreboard lookup failed. Picks the highest hype, else the earliest game."""
    wk = grp
    started = {(f["sport"], wk(f)) for f in data["fixtures"] if f["state"] != "pre" or f.get("vid")}
    groups = {}
    for sport, fx in cand.items():
        for f in fx: groups.setdefault((sport, wk(f)), []).append(f)
    for k, g in groups.items():
        if k in started or any(f["id"] in big for f in g): continue
        big.add(max(g, key=lambda f: (HY.get(f["id"], f.get("hype", -1)), -day(f["date"]).toordinal()))["id"])

def backfill_nfl(data):
    """NFL weeks already played that never got a mark: use the records printed before kick-off in the story and the TV slot."""
    by = {}
    for f in data["fixtures"]:
        if f["sport"] == "nfl" and f.get("week"): by.setdefault(f["week"], []).append(f)
    for wk, g in by.items():
        if any(f.get("big") for f in g): continue
        rows = nfl_rows(g)
        if rows: max(rows, key=lambda r: (r[1], -day(r[0]["date"]).toordinal()))[0]["big"] = 1

def main():
    path = sys.argv[1]; data = json.load(open(path)); today = datetime.date.today()
    cand = candidates(data, today); big = set(); counts = {}
    for sport, fx in cand.items():
        try:
            rows = football(sport, fx, today) if sport in FOOT else nfl_rows(fx) if sport == "nfl" else stakes_only(sport, fx)
        except Exception as e:
            print("hype skipped for", sport, type(e).__name__); continue
        if sport not in FOOT:
            ids = pick([(r[0], r[1], r[1], r[1]) for r in rows])
        else: ids = pick(rows)
        big |= ids; counts[sport] = (len(rows), len(ids))
    ensure_each(data, cand, big)
    backfill_nfl(data)
    for f in data["fixtures"]:
        if f["id"] in HY: f["hype"] = HY[f["id"]]
        elif f["state"] != "pre" or f.get("vid"): f.pop("hype", None)
        if f["id"] in big: f["big"] = 1
        elif f["state"] != "pre" or f.get("vid"): pass  # a played game keeps the mark it had before kick-off (Kazim, 30 Dec)
        elif day(f["date"]) < today - datetime.timedelta(days=1): f.pop("big", None)
        elif f["sport"] in cand and f["id"] in {x["id"] for x in cand[f["sport"]]} and f["sport"] in counts: f.pop("big", None)
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=1)
    print("big game marks (games considered, marked):", counts)

if __name__ == "__main__":
    main()
