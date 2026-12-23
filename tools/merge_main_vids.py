"""Keeps the test copy's data from falling behind live. Usage: merge_main_vids.py TEST.json MAIN.json
For every game in both files, adds any highlight video (vids), external link (ext) and first-video choice (vid)
that main has and test lacks. Never removes or reorders anything test already has. Prints counts only."""
import sys, json
test_path, main_path = sys.argv[1:3]
t = json.load(open(test_path)); m = {f['id']: f for f in json.load(open(main_path))['fixtures']}
games = vids = exts = 0
for f in t['fixtures']:
    g = m.get(f['id'])
    if not g or f.get('state') != 'done': continue
    changed = False
    have = {v['id'] for v in f.get('vids', [])}
    for v in g.get('vids', []):
        if v['id'] not in have:
            f.setdefault('vids', []).append(v); have.add(v['id']); vids += 1; changed = True
    urls = {x.get('url') for x in f.get('ext', [])}
    for x in g.get('ext', []):
        if x.get('url') not in urls:
            f.setdefault('ext', []).append(x); exts += 1; changed = True
    if not f.get('vid') and g.get('vid') and any(v['id'] == g['vid'] for v in f.get('vids', [])): f['vid'] = g['vid']; changed = True
    games += changed
if games: json.dump(t, open(test_path, 'w'), ensure_ascii=False, indent=1)
print(f'games topped up from live {games}, videos added {vids}, links added {exts}')
