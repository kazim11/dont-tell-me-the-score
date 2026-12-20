"""Rebuild fixtures[].vids from the YouTube Data API v3, using only Kazim's channels (sources.json).
Usage: python3 -I collect_api.py data.json [sport,...] [--write]     needs env YOUTUBE_API_KEY
Titles are used privately for matching and are never printed or stored. Output lists game ids, source and minutes only.
Rules: a video is kept only if public, embeddable and not region-blocked for GB (uk_ok). Listed longest first, so
short ones sit below long ones; fixtures[].vid = the first. No fallback to other channels."""
import sys, os, json, datetime, re
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
from ytapi import playlist_ids, details, uk_ok, embed_ok, region_ok
try: BLOCKED = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uk_blocked.json'))))
except Exception: BLOCKED = set()  # IDs that failed (error 100/101/150) on Kazim's UK device, from uk-check.html
import find as F

MAX_LEN = 30 * 60  # Kazim 20 Dec: raised from 20 minutes to 30; full games and longer shows stay out
BAD = ['u19', 'u21', 'u18', 'academy', 'women', 'classic', 'full show', 'react', 'preview', 'analy', 'press conference',
       'interview', 'match cam', 'live', 'watchalong', 'tactical', 'breakdown', 'reaction', 'podcast', 'all goals', 'mic', 'presser', '#shorts']
MONTHS = ['january','february','march','april','may','june','july','august','september','october','november','december']
_SRCJ = json.load(open(os.path.join(here, 'sources.json')))
SRC = {k: v for k, v in _SRCJ.items() if not k.startswith('_')}
NO_EMBED = set(_SRCJ.get('_no_embed', {}).get('channels', []))  # channels that answer Error 150 on Kazim's device: external link only
NICE = {'GAMETIME HIGHLIGHTS': 'Gametime Highlights'}
try: MANUAL = json.load(open(os.path.join(here, 'manual_vids.json')))  # {fixture id: [video ids Kazim gave us]}; kept even a little over the length cap
except Exception: MANUAL = {}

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

def match(v, f, names=True):
    t = v['title'].lower()
    if v['len'] < 45 or v['len'] > MAX_LEN or any(re.search(r'(?<![a-z0-9])' + re.escape(b), t) and not (b in ('live', 'mic') and re.search(b + r'[a-z]', t)) for b in BAD) or v['live'] != 'none': return False
    d0 = datetime.date.fromisoformat(f['date']); pub = datetime.date.fromisoformat(v['pub'][:10])
    if not (d0 <= pub <= d0 + datetime.timedelta(days=10)): return False
    if not date_ok(v['title'], f): return False
    F.d_sport = f['sport']
    if names and not (F.has(v['title'], f['home']) and F.has(v['title'], f['away'])): return False
    if f['sport'] == 'nba' and 'full game' not in t: return False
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

if __name__ == '__main__':
    data = sys.argv[1]; args = [a for a in sys.argv[2:] if not a.startswith('--')]
    only = args[0].split(',') if args else list(SRC)
    depth = next((int(a.split('=')[1]) for a in sys.argv if a.startswith('--depth=')), 400)  # fast lane reads only the newest uploads
    F.learn_espn_names()
    d = json.load(open(data)); pools = {s: load_pool(s, depth) for s in only}
    man = details(sorted({i for l in MANUAL.values() for i in l})) if MANUAL else {}
    dropped = {}
    cutoff = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()  # older games with a video are left alone
    for f in d['fixtures']:
        if f['state'] != 'done' or f['sport'] not in only: continue
        if f.get('vid') and (f['date'] < cutoff or depth < 400) and '--all' not in sys.argv: continue  # shallow (fast) reads only fill games with no video
        hits = [(i, v) for i, v in pools[f['sport']].items() if match(v, f)]
        if not hits: hits = one_team_fallback(f, pools[f['sport']], d['fixtures'])
        keep = []
        for i, v in hits:
            if uk_ok(v) and v['ch'] not in NO_EMBED and i not in BLOCKED and (not SRC[f['sport']].get('check_embed') or embed_ok(i)): keep.append({'id': i, 'src': NICE.get(v['ch'], v['ch']), 'len': v['len']})
            else: dropped.setdefault(f['id'], []).append(i)
        for mid in MANUAL.get(f['id'], []):  # videos Kazim supplied for this game: public and viewable in the UK is enough
            v = man.get(mid)
            if v and uk_ok(v) and not any(e['id'] == mid for e in keep): keep.append({'id': mid, 'src': NICE.get(v['ch'], v['ch']), 'len': v['len']})
        # No video can be played in the app: link the longest official one that is public and viewable in the UK as an external YouTube link
        # (the channel does not allow embedding, so YouTube's own page opens in a new tab and may show spoilers). BBC links are kept.
        ext = [x for x in (f.get('ext') or []) if x.get('src') != 'YouTube']
        if not keep:
            cand = sorted(((v['len'], i) for i, v in hits if region_ok(v)), reverse=True)
            if cand: ext.append({'src': 'YouTube', 'url': 'https://www.youtube.com/watch?v=' + cand[0][1], 'len': cand[0][0]})
        if ext: f['ext'] = ext
        else: f.pop('ext', None)
        keep.sort(key=lambda e: (e['id'] in BLOCKED, -e['len']))  # known-blocked go last; no bypass, they stay listed
        f['vids'] = keep; f['vid'] = keep[0]['id'] if keep else ''
        top = keep[0]['len'] // 60 if keep else None
        flag = 'NONE' if not keep else ('SHORT' if keep[0]['len'] < 600 else 'ok')
        print(f['id'], flag, [(e['src'], e['len'] // 60) for e in keep], 'blocked-by-api:', len(dropped.get(f['id'], [])))
    if '--write' in sys.argv:
        d['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1); print('written')
