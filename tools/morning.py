"""Morning health report. Prints counts only (never teams, titles or results). Exit code 0 always.
Usage: morning.py data.json runs.json   (runs.json = recent workflow runs from the GitHub API)
Writes report.md; the workflow posts it as one issue a day."""
import sys, json, datetime, urllib.request
now = datetime.datetime.now(datetime.timezone.utc)
today = now.date()
d = json.load(open(sys.argv[1]))
try: runs = json.load(open(sys.argv[2])).get('workflow_runs', [])
except Exception: runs = []
fx = d['fixtures']
names = {s['key']: s.get('name', s['key']) for s in d['sports']}
rows, problems = [], []

def row(label, status, note): rows.append(f"| {label} | {status} | {note} |")

# 1. Data freshness
age = (now - datetime.datetime.fromisoformat(d['updated'].replace('Z', '+00:00'))).total_seconds() / 3600
ok = age <= 14
row('Data freshness', '✅' if ok else '⚠️', f"last updated {age:.0f} h ago")
if not ok: problems.append('data is stale')

# 2. Updater runs in the last 24 h
rec = [r for r in runs if r.get('name') == 'Update data' and
       (now - datetime.datetime.fromisoformat(r['created_at'].replace('Z', '+00:00'))).total_seconds() <= 86400]
done = [r for r in rec if r.get('conclusion')]
bad = [r for r in done if r['conclusion'] not in ('success', 'skipped', 'cancelled')]
ok = bool(done) and len(bad) <= max(1, len(done) // 10)
row('Updater runs (24 h)', '✅' if ok else '⚠️', f"{len(done)} finished, {len(bad)} failed")
if not ok: problems.append('updater runs failing or missing')

# 3. Site reachable
for label, url in (('Live site', 'https://kazim11.github.io/dont-tell-me-the-score/'),
                   ('Live data file', 'https://kazim11.github.io/dont-tell-me-the-score/data.json')):
    try:
        code = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'health-check'}), timeout=20).status
    except Exception as e:
        code = getattr(e, 'code', 'no reply')
    ok = code == 200
    row(label, '✅' if ok else '⚠️', f"HTTP {code}")
    if not ok: problems.append(label + ' not reachable')

# 4. Highlights coverage per league, games that finished 2 to 9 days ago (updater stops looking after 48 h)
# and games from the last 48 h still waiting
for sp, nm in names.items():
    fin = [f for f in fx if f['sport'] == sp and f['state'] == 'done']
    def days(f): return (today - datetime.date.fromisoformat(f['date'])).days
    old = [f for f in fin if 2 <= days(f) <= 9]
    gap = [f for f in old if not (f.get('vid') or f.get('ext'))]
    new = [f for f in fin if days(f) <= 1]
    wait = [f for f in new if not (f.get('vid') or f.get('ext'))]
    if not old and not new:
        row(nm, '💤', 'no recent games (off-season or break)'); continue
    bad = len(old) >= 4 and len(gap) / len(old) > 0.5
    row(nm, '⚠️' if bad else '✅', f"{len(old) - len(gap)} of {len(old)} older games linked; {len(wait)} of {len(new)} recent still waiting")
    if bad: problems.append(f"{nm}: many games without highlights")

# 5. Upcoming fixtures in the next 7 days
for sp, nm in names.items():
    up = [f for f in fx if f['sport'] == sp and f['state'] == 'pre' and 0 <= (datetime.date.fromisoformat(f['date']) - today).days <= 7]
    all_pre = [f for f in fx if f['sport'] == sp and f['state'] == 'pre']
    row(f"{nm} upcoming", '✅' if up else '💤', f"{len(up)} games in the next 7 days" + ('' if all_pre else ' (none scheduled)'))

# 6. Data quality
miss = [f for f in fx if f['state'] == 'done' and f.get('rating') is None and f.get('score') is None]
row('Ratings', '✅' if len(miss) <= 3 else '⚠️', f"{len(miss)} finished games without a rating")
if len(miss) > 3: problems.append('games missing ratings')
dup = len(fx) - len({f['id'] for f in fx})
row('Duplicate game ids', '✅' if not dup else '⚠️', str(dup))
if dup: problems.append('duplicate ids')

head = ('**All good.**' if not problems else '**Needs a look:** ' + '; '.join(problems) + '.')
out = f"{head}\n\n_{today.strftime('%A %-d %B %Y')}. Counts only, no results._\n\n| Check | Status | Detail |\n|---|---|---|\n" + '\n'.join(rows) + '\n'
open('report.md', 'w').write(out)
print('morning report: problems =', len(problems))
