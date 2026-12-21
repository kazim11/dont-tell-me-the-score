"""Quiet daily health check. Prints counts only (never teams, titles or results). Exit code 0 always.
Writes problem=true and the report to $GITHUB_OUTPUT / health.txt when something needs attention, so the workflow can open ONE issue."""
import sys, os, json, datetime
now = datetime.datetime.now(datetime.timezone.utc)
d = json.load(open(sys.argv[1])); problems = []
age = (now - datetime.datetime.fromisoformat(d['updated'].replace('Z', '+00:00'))).total_seconds() / 3600
if age > 14: problems.append(f"data.json was last updated {age:.0f} hours ago (updates should land at least every 8 hours)")
for sp in sorted({f['sport'] for f in d['fixtures']}):
    old = [f for f in d['fixtures'] if f['sport'] == sp and f['state'] == 'done' and 2 <= (now.date() - datetime.date.fromisoformat(f['date'])).days <= 9]
    gap = [f for f in old if not (f.get('vid') or f.get('ext'))]
    if len(old) >= 4 and len(gap) / len(old) > 0.5: problems.append(f"{sp}: {len(gap)} of {len(old)} games from the last 9 days have no highlight video")
print('health problems:', len(problems))
for p in problems: print(' -', p)
if problems:
    open('health.txt', 'w').write('\n'.join('- ' + p for p in problems) + '\n')
    open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a').write('problem=true\n')
