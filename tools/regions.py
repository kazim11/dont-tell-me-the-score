"""Country tags and US sources (Kazim 25 Dec 2026: the site has a UK / US switch).
Usage: python3 -I tools/regions.py data.json [--write]      needs env YOUTUBE_API_KEY
1. Tags every linked video with no:[country codes] = where YouTube says it cannot be watched (embeddable, public, regionRestriction),
   for the countries in COUNTRIES. A video with no tag plays in all of them. ~1 API unit per 50 videos.
2. Adds US-only official sources (sources.json _us) to played games that do not have them yet, matched with collect_api.match.
Titles are read in memory only; output lists counts and game ids, never titles or results."""
import sys, os, json, datetime
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import ytapi, collect_api as C, find as F
from ytapi import playlist_ids, details, embed_ok
COUNTRIES = ['GB', 'US']

def blocked_in(v):
    """Countries from COUNTRIES where this video cannot be played as an embed."""
    out = []
    for c in COUNTRIES:
        if not v['embeddable'] or v['privacy'] != 'public': out.append(c)
        elif v['allowed'] is not None and c not in v['allowed']: out.append(c)
        elif v['blocked'] and c in v['blocked']: out.append(c)
    return out

def tag(d):
    ids = sorted({e['id'] for f in d['fixtures'] for e in f.get('vids') or []})
    info = details(ids); n = 0
    for f in d['fixtures']:
        for e in f.get('vids') or []:
            v = info.get(e['id'])
            if not v: continue  # unreadable: leave the entry as it was
            no = blocked_in(v)
            if no and e.get('no') != no: e['no'] = no; n += 1
            elif not no and 'no' in e: del e['no']; n += 1
    print('videos checked', len(ids), 'tags changed', n)

def add_us(d, depth=300):
    cfg = C._SRCJ.get('_us', {}); added = 0
    for sport, src in cfg.items():
        pool = {}
        for chid in src['ids']: pool.update(details(playlist_ids('UU' + chid[2:], depth)))
        pool = {i: v for i, v in pool.items() if v['chid'] in src['ids']}
        for f in d['fixtures']:
            if f['sport'] != sport or f['state'] != 'done': continue
            vids = f.setdefault('vids', []); have = {e['id'] for e in vids}
            if any(e['src'] == src['name'] for e in vids): continue
            F.d_sport = sport
            hits = [(i, v) for i, v in pool.items() if i not in have and v['embeddable'] and v['privacy'] == 'public' and C.match(v, f)]
            if not hits: continue
            i, v = max(hits, key=lambda h: h[1]['len'])
            vids.append({'id': i, 'src': src['name'], 'len': v['len'], 'pub': v['pub'].replace('+00:00', 'Z'), 'no': blocked_in(v)}); added += 1
            f['vid'] = f.get('vid') or ''  # the UK link (if any) stays first; a US-only game keeps vid empty (the app reads vids)
    print('US sources added', added)

if __name__ == '__main__':
    data = sys.argv[1]; d = json.load(open(data))
    F.learn_espn_names(); tag(d); add_us(d)
    print('YouTube units', ytapi.UNITS)
    if '--write' in sys.argv: json.dump(d, open(data, 'w'), ensure_ascii=False, indent=1); print('written')
