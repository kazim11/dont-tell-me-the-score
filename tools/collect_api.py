"""Rebuild fixtures[].vids from the YouTube Data API v3, using only Kazim's channels (sources.json).
Usage: python3 -I collect_api.py data.json [sport,...] [--write]     needs env YOUTUBE_API_KEY
Titles are used privately for matching and are never printed or stored. Output lists game ids, source and minutes only.
Rules: a video is kept only if public, embeddable and not region-blocked for GB (uk_ok). Listed longest first, so
short ones sit below long ones; fixtures[].vid = the first. No fallback to other channels."""
import sys, os, json, datetime, re
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import ytapi
from ytapi import playlist_ids, details, uk_ok, embed_ok, region_ok, is_short
try: BLOCKED = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uk_blocked.json'))))
except Exception: BLOCKED = set()  # IDs that failed (error 100/101/150) on Kazim's UK device, from uk-check.html
import find as F

MAX_LEN = 30 * 60  # Kazim 20 Dec: raised from 20 minutes to 30; full games and longer shows stay out
BAD = ['u19', 'u21', 'u18', 'academy', 'women', 'classic', 'full show', 'react', 'preview', 'analy', 'press conference',
       'interview', 'match cam', 'live', 'watchalong', 'tactical', 'breakdown', 'reaction', 'podcast', 'all goals', 'mic', 'presser', '#shorts']

# Kazim 20 Dec: only real match highlights. A title must say it is a highlights video, and must not be talk, reaction, press
# conference, behind-the-scenes or a goals-only reel. Titles are read here in memory only, never stored or printed.
YES = re.compile(r'highlight|extended|full game|resumen|resum[eé]|resum |sintesi|samenvatting|melhores momentos|özet|ozet|zusammenfassung')
NOT = re.compile(r'press conf|presser|rueda de prensa|roda de premsa|bas[iı]n toplant|post[- ]?(match|game|partido|partit)|postpartit|reaction|reacci|declaraci|interview|entrevista|'
                 r'\binside\b|pitchside|warm[- ]?up|aftermovie|behind the scenes|celebraci|\btunnel\b|preview|previa|analysis|an[aá]lisis|'
                 r'all (the )?(\w+ )?goals|every goal|goals (from|of)|\btop \d+|best of|goal of the|player ratings|'
                 r'\b(debate|podcast|show|studio|talk|verdict|reacts?|live|stream|mic.?d|vlog|training|lineup|line-up|team news)\b')
FLOOR = {'nba': 240, 'nfl': 240}  # shortest real highlight in seconds per league (football 2 minutes); single-goal clips are shorter
def real_highlight(title):
    t = title.lower()
    n = NOT.search(t)
    if n and n.group(0) == 'show' and 'highlight' in t: n = NOT.search(t.replace('show', ' ', 1))  # 'Highlights Show' is a highlights video; a studio show without 'highlights' stays out (21 Dec)
    return bool(YES.search(t)) and not n
MONTHS = ['january','february','march','april','may','june','july','august','september','october','november','december']
_SRCJ = json.load(open(os.path.join(here, 'sources.json')))
SRC = {k: v for k, v in _SRCJ.items() if not k.startswith('_')}
NO_EMBED = set(_SRCJ.get('_no_embed', {}).get('channels', []))  # channels that answer Error 150 on Kazim's device: external link only
NICE = {'GAMETIME HIGHLIGHTS': 'Gametime Highlights'}
try: MANUAL = json.load(open(os.path.join(here, 'manual_vids.json')))  # {fixture id: [video ids Kazim gave us]}; kept even a little over the length cap
except Exception: MANUAL = {}

def uk_vids(f): return [e for e in (f.get('vids') or []) if 'GB' not in e.get('no', [])]  # sources UK viewers can play (US-only ones carry no:['GB'], tools/regions.py)
def us_only(f): return [e for e in (f.get('vids') or []) if 'GB' in e.get('no', [])]  # kept as they are by every UK pass

def load_pool(sport, depth=400):
    ids = []
    skip = set(SRC[sport].get('only_playlist_ids', []))  # channels read through the playlist only
    for cid in SRC[sport]['ids']:
        if cid not in skip: ids += playlist_ids('UU' + cid[2:], depth)
    if SRC[sport].get('playlist'): ids += playlist_ids(SRC[sport]['playlist'], depth)
    pool = details(list(dict.fromkeys(ids)))
    chids = set(SRC[sport]['ids'])
    return {i: v for i, v in pool.items() if v['chid'] in chids}

def date_ok(title, f):
    m = re.search(r'(' + '|'.join(MONTHS) + r') (\d{1,2}),? (20\d\d)', title.lower())
    return True if not m else f"{m.group(3)}-{MONTHS.index(m.group(1)) + 1:02d}-{int(m.group(2)):02d}" == f['date']

# Kazim 20 Dec: a League Cup tie against another club was linked to a league game. A title must name this game's two sides and no cup.
CUP = re.compile(r'carabao|league cup|\befl\b|fa cup|copa del rey|supercopa|community shield|europa league|conference league|nations league|\bquarter|\bsemi|\bfinal\b|\bcup\b|\bpokal\b|\bcoupe\b|friendly|pre-season|preseason')
SIDES = re.compile(r'\s(?:v|vs\.?|-|\u2013)\s|\d+\s*[-\u2013:]\s*\d+')
def sides_ok(title, f):
    """True when the title is about this fixture: no cup or other competition word (unless the fixture's own competition has it), and
    if the title reads 'A v B' or 'A 2-1 B', the two sides are this game's two clubs, one each side."""
    t = title.lower()
    if f['sport'] == 'football' or f['sport'] in ('epl', 'laliga', 'ucl'):
        if CUP.search(t) and not CUP.search(f.get('comp', '').lower()): return False  # cup words only matter for football; NBA Cup group games are normal NBA games (21 Dec)
    m = SIDES.search(t)
    if not m: return True
    left, right = re.split(r'[|:]', t[:m.start()])[-1], re.split(r'[|:(]|\s[-\u2013]\s', t[m.end():])[0]  # the club name on each side only, not trailing words
    hl, al, hr, ar = F.has(left, f['home']), F.has(left, f['away']), F.has(right, f['home']), F.has(right, f['away'])
    if (hl and ar) or (al and hr): return True
    return hl and al and not hr and not ar  # 'A v B Full Game Highlights - 8 December 2026': the dash only separates a date or suffix, both clubs sit left of it (21 Dec: this wrongly dropped NBA links)

def match(v, f, names=True):
    t = v['title'].lower()
    if not real_highlight(v['title']) or v['len'] < FLOOR.get(f['sport'], 120) or v['len'] > MAX_LEN or any(re.search(r'(?<![a-z0-9])' + re.escape(b), t) and not (b in ('live', 'mic') and re.search(b + r'[a-z]', t)) for b in BAD) or v['live'] != 'none': return False
    d0 = datetime.date.fromisoformat(f['date']); pub = datetime.date.fromisoformat(v['pub'][:10])
    if not (d0 <= pub <= d0 + datetime.timedelta(days=10)): return False
    if not date_ok(v['title'], f): return False
    F.d_sport = f['sport']
    if names and not (F.has(v['title'], f['home']) and F.has(v['title'], f['away']) and sides_ok(v['title'], f)): return False
    if not names and f['sport'] in ('epl', 'laliga', 'ucl') and CUP.search(v['title'].lower()) and not CUP.search(f.get('comp', '').lower()): return False
    if f['sport'] == 'nba' and 'full game' not in t and not ('highlight' in t and v['len'] >= 300): return False  # other channels (team, ESPN) may word it 'game highlights'; player clips are under 5 minutes
    if f['sport'] == 'nfl':  # only the official 'Game Highlights' for this week (titles hold week numbers, never results)
        if 'highlights' not in t or 'full game' in t: return False
        w = re.search(r'week (\d+)', t)
        if w and int(w.group(1)) != f['week']: return False
    return True

def one_team_fallback(f, pool, fixtures):
    """No two-team match: accept a video from the same channels, posted 0-36h after kick-off, whose title names exactly one of the two
    teams, when it fits no other game and neither team has another game within 3 days. Catches unusual spellings of the other club."""
    if f['sport'] in ('nba', 'nfl') or not f.get('ko'): return []
    ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')); F.d_sport = f['sport']; out = []
    for i, v in pool.items():
        pub = datetime.datetime.fromisoformat(v['pub'].replace('Z', '+00:00'))
        if not (datetime.timedelta(0) <= pub - ko <= datetime.timedelta(hours=36)) or v['len'] < 60: continue
        if not match(v, f, names=False): continue
        a, b = F.has(v['title'], f['home']), F.has(v['title'], f['away'])
        if a == b: continue
        if not re.search(r'(?<![a-z0-9])(v|vs)(?![a-z0-9])', v['title'].lower()): continue  # must read like a match title (X v Y), not a feature on one club
        team = f['home'] if a else f['away']
        d0 = datetime.date.fromisoformat(f['date'])
        others = [g for g in fixtures if g['id'] != f['id'] and g['sport'] == f['sport'] and team in (g['home'], g['away'])
                  and abs((datetime.date.fromisoformat(g['date']) - d0).days) <= 3]
        if others: continue
        out.append((i, v))
    return out

SINGLE = ('nba', 'nfl')  # NBA = Gametime Highlights only, NFL = official NFL channel only (Kazim, 20 Dec)
def audit(d):
    """Remove every linked video whose title is not a real match-highlights video. Returns {sport: removed}. Never prints titles."""
    ids = list({e['id'] for f in d['fixtures'] for e in f.get('vids') or []})
    info = details(ids); out = {}
    for f in d['fixtures']:
        if f['sport'] == 'f1': continue  # Formula 1 titles are checked by f1.py's own matcher
        F.d_sport = f['sport']
        vids = f.get('vids') or []
        keep = [e for e in vids if e['id'] in info and not is_short(e['id'], info[e['id']]['len']) and (f['sport'] not in SINGLE or info[e['id']]['chid'] in SRC[f['sport']]['ids']) and real_highlight(info[e['id']]['title']) and info[e['id']]['len'] >= FLOOR.get(f['sport'], 120) and (f['sport'] in SINGLE or sides_ok(info[e['id']]['title'], f))]
        for e in keep: e['pub'] = info[e['id']]['pub'].replace('+00:00', 'Z')  # upload time (UTC), used for the app's 'New' flag; no extra quota
        if len(keep) != len(vids):
            out[f['sport']] = out.get(f['sport'], 0) + len(vids) - len(keep)
            f['vids'] = keep; f['vid'] = keep[0]['id'] if keep else ''
    return out

def second_pass(d, only, depth, everything=False):
    """Kazim 20 Dec: every played game should have two sources. For games with fewer than two distinct channels, search the
    universal extra channels first (sources.json extra_ids), then the two clubs' own channels (_teams). Existing links stay.
    Adds at most the longest video per channel. Prints game ids and counts only."""
    teams = _SRCJ.get('_teams', {}); cache = {}; today = datetime.date.today()
    def pool_of(chid, deep=100):
        if chid not in cache:
            try: cache[chid] = {i: v for i, v in details(playlist_ids('UU' + chid[2:], min(deep, 100 if depth < 150 else 150))).items() if v['chid'] == chid}
            except SystemExit: cache[chid] = {}; print('channel without readable uploads:', chid)  # e.g. a channel with no public uploads
        return cache[chid]
    got = {}; start = ytapi.UNITS; SECOND_BUDGET = 150  # units one run may spend on second sources; newest games first
    for f in sorted(d['fixtures'], key=lambda x: x['date'], reverse=True):
        sp = f['sport']
        if f['state'] != 'done' or sp not in only: continue
        if ytapi.UNITS - start > SECOND_BUDGET and not everything: print('second-source budget used; the rest waits for the next full run'); break
        ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) if f.get('ko') else datetime.datetime.fromisoformat(f['date'] + 'T23:59:00+00:00')
        if not everything and datetime.datetime.now(datetime.timezone.utc) - ko > datetime.timedelta(hours=48): continue  # Kazim 21 Dec: second sources are only searched for 48 hours after the game; after that one source is final
        vids = list(f.get('vids') or [])
        if f.get('vid') and not vids: vids = [{'id': f['vid'], 'src': '?', 'len': 0}]
        vids = [e for e in vids if 'GB' not in e.get('no', [])] + us_only(f) if f.get('vids') else vids
        have = {e['src'] for e in vids if 'GB' not in e.get('no', [])}
        if len(have) >= 2: continue
        def add(chids, label, deep=100):
            for chid in chids:
                if len({e['src'] for e in vids if 'GB' not in e.get('no', [])}) >= 2 and label == 'team': return
                best = None
                for i, v in pool_of(chid, deep).items():
                    src = NICE.get(v['ch'], v['ch'])
                    if src in {e['src'] for e in vids} or i in {e['id'] for e in vids}: continue
                    if not match(v, f) or not uk_ok(v) or i in BLOCKED or v['ch'] in NO_EMBED: continue
                    if best is None or v['len'] > best[1]['len']: best = (i, v)
                if best and embed_ok(best[0]):
                    vids.append({'id': best[0], 'src': NICE.get(best[1]['ch'], best[1]['ch']), 'len': best[1]['len'], 'pub': best[1]['pub'].replace('+00:00', 'Z')}); got[label] = got.get(label, 0) + 1
        F.d_sport = sp
        add(SRC[sp].get('extra_ids', []), 'universal', 150)
        if len({e['src'] for e in vids if 'GB' not in e.get('no', [])}) < 2:
            add([teams.get(sp, {}).get(t) for t in (f['home'], f['away']) if teams.get(sp, {}).get(t)], 'team')
        if len(vids) > len(f.get('vids') or []):
            vids.sort(key=lambda e: (e['id'] in BLOCKED, -e['len']))
            f['vids'] = vids; f['vid'] = vids[0]['id']
            keep_ext = [x for x in (f.get('ext') or []) if x.get('src') != 'YouTube']  # a playable video replaces the external YouTube link
            if keep_ext: f['ext'] = keep_ext
            else: f.pop('ext', None)
    print('second sources added', got)
    print('units spent on second sources', ytapi.UNITS - start)

if __name__ == '__main__':
    data = sys.argv[1]; args = [a for a in sys.argv[2:] if not a.startswith('--')]
    only = args[0].split(',') if args else list(SRC)
    depth = next((int(a.split('=')[1]) for a in sys.argv if a.startswith('--depth=')), 200)  # fast lane reads only the newest uploads
    F.learn_espn_names()
    d = json.load(open(data)); print('removed (not real highlights):', audit(d)) if '--no-audit' not in sys.argv else None; pools = {s: load_pool(s, depth) for s in only}
    man = details(sorted({i for l in MANUAL.values() for i in l})) if MANUAL else {}
    dropped = {}
    cutoff = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()  # older games with a video are left alone
    for f in d['fixtures']:
        if f['state'] != 'done' or f['sport'] not in only: continue
        ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) if f.get('ko') else datetime.datetime.fromisoformat(f['date'] + 'T23:59:00+00:00')
        if datetime.datetime.now(datetime.timezone.utc) - ko > datetime.timedelta(hours=48) and '--all' not in sys.argv: continue  # Kazim 21 Dec: only games from the last 48 hours are searched; a game with no video after 48 hours never gets one
        if (uk_vids(f) or (f.get('vid') and not f.get('vids')) or any(x.get('src') == 'YouTube' for x in (f.get('ext') or []))) and '--all' not in sys.argv: continue  # Kazim 21 Dec: a game that already has a highlight is never searched again (a short feed read can then never wipe it). --all re-checks everything by hand. #  # NFL external links count as a video: a shallow pool must not wipe them  # shallow (fast) reads only fill games with no video
        hits = [(i, v) for i, v in pools[f['sport']].items() if match(v, f)]
        if not hits: hits = one_team_fallback(f, pools[f['sport']], d['fixtures'])
        if not hits and f['sport'] == 'nfl' and any(x.get('src') == 'YouTube' for x in (f.get('ext') or [])): continue  # a short or failed feed read (quota switch, old week past the depth) must never wipe an NFL link already found; 21 Dec 2026
        keep = []
        for i, v in hits:
            if uk_ok(v) and v['ch'] not in NO_EMBED and i not in BLOCKED and (not SRC[f['sport']].get('check_embed') or embed_ok(i)): keep.append({'id': i, 'src': NICE.get(v['ch'], v['ch']), 'len': v['len'], 'pub': v['pub'].replace('+00:00', 'Z')})
            else: dropped.setdefault(f['id'], []).append(i)
        for mid in MANUAL.get(f['id'], []):  # videos Kazim supplied for this game: public and viewable in the UK is enough
            v = man.get(mid)
            if v and uk_ok(v) and not any(e['id'] == mid for e in keep) and (not SRC[f['sport']].get('check_embed') or embed_ok(mid)): keep.append({'id': mid, 'src': NICE.get(v['ch'], v['ch']), 'len': v['len'], 'pub': v['pub'].replace('+00:00', 'Z')})
        # No video can be played in the app: link the longest official one that is public and viewable in the UK as an external YouTube link
        # (the channel does not allow embedding, so YouTube's own page opens in a new tab and may show spoilers). BBC links are kept.
        ext = [x for x in (f.get('ext') or []) if x.get('src') != 'YouTube']
        if not keep:
            cand = sorted(((v['len'], i) for i, v in hits if region_ok(v)), reverse=True)
            if cand: ext.append({'src': 'YouTube', 'url': 'https://www.youtube.com/watch?v=' + cand[0][1], 'len': cand[0][0]})
        if ext: f['ext'] = ext
        else: f.pop('ext', None)
        keep.sort(key=lambda e: (e['id'] in BLOCKED, -e['len']))  # known-blocked go last; no bypass, they stay listed
        keep += us_only(f)  # US-only sources stay (25 Dec)
        f['vids'] = keep; f['vid'] = keep[0]['id'] if keep else ''
        top = keep[0]['len'] // 60 if keep else None
        flag = 'NONE' if not keep else ('SHORT' if keep[0]['len'] < 600 else 'ok')
        print(f['id'], flag, [(e['src'], e['len'] // 60) for e in keep], 'blocked-by-api:', len(dropped.get(f['id'], [])))
    if '--no-second' not in sys.argv: second_pass(d, only, depth, '--all-second' in sys.argv)
    if '--write' in sys.argv:
        d['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1); print('written')
    print('YouTube units used by this step', ytapi.UNITS)
