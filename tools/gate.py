"""Fast-lane gate. Decides which leagues are worth polling YouTube for right now, to save API quota.
A game is DUE once it should have finished (kick-off plus a typical length per sport) and has no video yet.
Polling backs off with age: every run (20 min) for 3 hours after the expected end, then every second hour up to 36 hours.
Older games are left to the 4 daily full runs. Writes run=, sports= and night= to $GITHUB_OUTPUT. Prints counts only, no teams."""
import sys, os, json, datetime
now = datetime.datetime.now(datetime.timezone.utc)
LENGTH = {'epl': 115, 'laliga': 115, 'ucl': 115, 'nba': 155, 'nfl': 200, 'f1': 120}  # minutes from kick-off to full time
d = json.load(open(sys.argv[1])); due = {}
for f in d['fixtures']:
    if f['state'] == 'postponed' or f.get('vid') or not f.get('ko'): continue
    end = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')) + datetime.timedelta(minutes=LENGTH.get(f['sport'], 120))
    age = (now - end).total_seconds() / 3600
    if age < 0.25 or age > 36: continue
    if age <= 3 or (now.hour % 2 == 0 and now.minute < 20): due[f['sport']] = due.get(f['sport'], 0) + 1
night = 0 <= now.hour < 8  # NBA fixtures are added overnight; this needs no YouTube quota
go = bool(due) or night
print(f"leagues due for a highlight check: {due}; overnight NBA window: {night}; run: {go}")
out = open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a')
out.write(f"run={'true' if go else 'false'}\nsports={','.join(sorted(due))}\n")
