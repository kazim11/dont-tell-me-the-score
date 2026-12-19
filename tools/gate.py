"""Fast-lane gate. Prints run=true only when it is worth doing a fast run: a game kicked off between 1h45 and 36h ago and has
no video yet, or it is the overnight NBA window. Writes to $GITHUB_OUTPUT. Prints no team names."""
import sys, os, json, datetime
now = datetime.datetime.now(datetime.timezone.utc)
d = json.load(open(sys.argv[1])); pending = 0
for f in d['fixtures']:
    if f['state'] == 'postponed' or f.get('vid') or not f.get('ko'): continue
    k = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00'))
    if datetime.timedelta(minutes=105) <= now - k <= datetime.timedelta(hours=36): pending += 1
night = 0 <= now.hour < 8
go = pending > 0 or night
print(f"games waiting for a video: {pending}; overnight NBA window: {night}; run: {go}")
open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a').write(f"run={'true' if go else 'false'}\n")
