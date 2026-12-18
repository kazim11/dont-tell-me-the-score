"""Spoiler-free watch score. Prints only fixture id, stakes, drama, total and rating.
Usage: python3 -I score.py /mnt/project-files/app/data.json [--write]
"""
import json, sys, re, urllib.request, unicodedata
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

def soccer_score(comp, table, sport):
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
    dr = min(total * 8, 40) + late * 10 + late_swing * 12 + changes * 8 + reds * 8 + pens * 4
    if margin <= 1 and total > 0: dr += 15
    if margin >= 4: dr -= 15
    if total == 0: dr -= 10
    # underdog (ranked 6+ places lower) avoided defeat
    hw = h.get("winner"); aw = a.get("winner")
    if (rh - ra >= 6 and not aw) or (ra - rh >= 6 and not hw): dr += 15
    return st, max(0, min(dr, 100))

# ---------- NBA ----------
def nba_score(ev):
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
    st = min(st, 100)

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
    return st, max(0, min(dr, 100))

RANGE = {1: (2, 4), 2: (5, 7), 3: (8, 10)}

def band(items):
    """items: list of (id, total, stakes). Top ~20% -> 3, bottom ~30% -> 1, else 2. High stakes never 1.
    Also a 1-10 score: spread by rank inside the band's range (😴 2-4, 🍿 5-7, 🔥 8-10)."""
    order = sorted(items, key=lambda x: -x[1])
    n = len(order); out = {}
    n3 = max(1, round(n * .2)); n1 = round(n * .3)
    for i, (fid, tot, st) in enumerate(order):
        r = 3 if i < n3 else 1 if i >= n - n1 else 2
        if st >= 60 and r < 2: r = 2
        out[fid] = [r, None]
    for r, (lo, hi) in RANGE.items():
        ids = [fid for fid, _, _ in order if out[fid][0] == r]
        k = len(ids)
        for j, fid in enumerate(ids):
            out[fid][1] = hi if k == 1 else round(hi - (hi - lo) * j / (k - 1))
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
        for date in sorted({f["date"] for f in lal}):
            sb = get(f"{API}/soccer/{code}/scoreboard?dates={date.replace('-', '')}")
            for ev in sb.get("events", []):
                comp = ev["competitions"][0]
                h = next(c for c in comp["competitors"] if c["homeAway"] == "home")
                fid = f"{sport}-{date}-{team_slug(h['team'])}"
                if any(f["id"] == fid for f in lal):
                    res[fid] = soccer_score(comp, table, sport)
    nba = [f for f in done if f["sport"] == "nba"]
    for date in sorted({f["date"] for f in nba}):
        sb = get(f"{API}/basketball/nba/scoreboard?dates={date.replace('-', '')}")
        for ev in sb.get("events", []):
            h = next(c for c in ev["competitions"][0]["competitors"] if c["homeAway"] == "home")
            fid = f"nba-{date}-{team_slug(h['team'])}"
            if any(f["id"] == fid for f in nba):
                res[fid] = nba_score(ev)
    ratings = {}
    for sport in ("laliga", "epl", "ucl", "nba"):
        items = [(fid, .4 * s + .6 * d, s) for fid, (s, d) in res.items() if fid.startswith(sport)]
        ratings.update(band(items))
    for f in done:
        r, sc = ratings.get(f["id"], (None, None))
        s, d = res.get(f["id"], (None, None))
        print(f"{f['id']:45s} stakes={s} drama={d} rating={r} score={sc}")
        if write and r: f["rating"] = r; f["score"] = sc
    if write:
        json.dump(data, open(path, "w"), ensure_ascii=False, indent=1)
        print("written")

main()
