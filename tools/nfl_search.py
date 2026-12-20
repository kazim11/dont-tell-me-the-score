"""NFL highlights from a YouTube search (Kazim chose this on 20 Dec 2026, because the official NFL and team channels block embedding).
Used only for games the official feed could not fill. Every candidate must: be public, embeddable in YouTube's own embed page,
viewable in GB (as far as the API can show), run 4-20 minutes, be published 0-10 days after kick-off, name both teams, say
'highlights', and carry the same week number if it names one. Titles are matched privately and never stored or printed.
Search costs 100 API quota units a call, so a run is capped (MAX_SEARCHES)."""
import re, datetime
from ytapi import api, details, uk_ok, embed_ok
import find as F
MAX_SEARCHES = 10; used = 0
BAD = ['preview', 'predict', 'react', 'podcast', 'live', 'watchalong', 'watch along', 'full game', 'full show', 'madden', 'simulation', 'sim ',
       'fantasy', 'picks', 'analysis', 'breakdown', 'interview', 'press conference', 'mic', 'top plays', 'top 10', 'every', '#shorts', 'trailer', 'recap show']

def find(f):
    """Returns the kept list [{id, src, len}] (longest first) for one finished NFL game, or []. No result stored besides ids."""
    global used
    if used >= MAX_SEARCHES or not f.get('ko'): return []
    used += 1
    h, a = f['home'].split()[-1], f['away'].split()[-1]
    ko = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00'))
    r = api('search', part='snippet', type='video', q=f"{a} vs {h} highlights week {f['week']} 2026", maxResults=25, videoEmbeddable='true',
            publishedAfter=ko.strftime('%Y-%m-%dT%H:%M:%SZ'), publishedBefore=(ko + datetime.timedelta(days=10)).strftime('%Y-%m-%dT%H:%M:%SZ'))
    ids = [i['id']['videoId'] for i in r.get('items', [])]
    out = []; F.d_sport = 'nfl'
    for i, v in details(ids).items():
        t = v['title'].lower()
        if not (240 <= v['len'] <= 1200) or v['live'] != 'none' or 'highlight' not in t: continue
        if any(re.search(r'(?<![a-z0-9])' + re.escape(b), t) for b in BAD): continue
        if not (F.has(v['title'], f['home']) and F.has(v['title'], f['away'])): continue
        w = re.search(r'week (\d+)', t)
        if w and int(w.group(1)) != f['week']: continue
        if uk_ok(v) and embed_ok(i): out.append({'id': i, 'src': v['ch'], 'len': v['len']})
    return sorted(out, key=lambda e: -e['len'])[:5]
