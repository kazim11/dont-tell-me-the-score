"""Regression test: every game that already has a linked video must still match its own video. Prints counts and game ids only.
Usage: YOUTUBE_API_KEY=... python3 -I tools/test_matching.py data.json"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect_api as C, ytapi
C.F.learn_espn_names()
d = json.load(open(sys.argv[1]))
fx = [f for f in d['fixtures'] if f.get('vid') and f['state'] == 'done']
det = ytapi.details(sorted({e['id'] for f in fx for e in f.get('vids', [])}))
bad = []; n = 0
for f in fx:
    for e in f.get('vids', []):
        v = det.get(e['id'])
        if not v or e['id'] in C.MANUAL.get(f['id'], []): continue  # removed from YouTube since, or a video Kazim supplied by hand
        n += 1; C.F.d_sport = f['sport']
        if not C.match(v, f): bad.append(f['id'])
print('checked', n, 'links;', 'not matching:', len(bad), sorted(set(bad))[:10])
sys.exit(1 if bad else 0)
