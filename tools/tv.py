"""UK TV channel for upcoming Premier League, NFL and NBA games (field tv = list of channel names, empty when none is listed).
Source: the Premier League's own broadcast feed that powers premierleague.com/en/watch-live (UK view, countryCodes=GB).
Only TV channels are kept (radio is dropped); a game with no listed UK channel gets no field. Prints counts only.
NFL: the listings on skysports.com/watch/nfl-on-sky (Sky Sports games only; a game that page does not list is left blank).
Usage: python3 -I tools/tv.py data.json [--write]"""
import sys, json, re, html, datetime, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
API = 'https://api.premierleague.com/broadcasting/'
def get(path, **p):
    req = urllib.request.Request(API + path + '?' + urllib.parse.urlencode(p, safe=','), headers={'User-Agent': 'Mozilla/5.0'})
    return json.load(urllib.request.urlopen(req, timeout=30))
def norm(s): return re.sub(r'[^a-z0-9]', '', re.sub(r'\b(afc|fc)\b', '', s.lower().replace('&', 'and')))
def events(start, end):
    out, page = [], 0
    while True:
        d = get('events', pageSize=100, page=page, fromDate=start + 'T00:00:00.000Z', toDate=end + 'T23:59:59.999Z')
        out += d.get('content', [])
        if page + 1 >= d.get('pageInfo', {}).get('numPages', 1): return out
        page += 1
def nick(s): return s.split()[-1].lower()
def sky_page(code, label):
    """[(uk_date, away, home, [channels])] from Sky's NFL page; only future listings are used."""
    req = urllib.request.Request(f'https://www.skysports.com/watch/{code}', headers={'User-Agent': 'Mozilla/5.0'})
    page = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'ignore')
    page = re.sub(r'<script.*?</script>|<style.*?</style>', '', page, flags=re.S)
    lines = [html.unescape(l).strip() for l in re.sub(r'<[^>]+>', '\n', page).split('\n') if l.strip()]
    today = datetime.date.today(); out = []; day = None
    for i, l in enumerate(lines):
        m = re.fullmatch(r'(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2})(?:st|nd|rd|th) (\w+)', l)
        if m:
            try: dt = datetime.datetime.strptime(f'{m.group(1)} {m.group(2)} {today.year}', '%d %B %Y').date()
            except ValueError: day = None; continue
            if dt < today - datetime.timedelta(days=200): dt = dt.replace(year=today.year + 1)
            day = dt; continue
        g = re.fullmatch(r'(?:LIVE )?' + label + r': (.+) @ (.+)', l)
        if g and day and i + 1 < len(lines):
            ch = [re.sub(r'\s*\(\d\d:\d\d\)$', '', c).strip() for c in lines[i + 1].split(',')]
            ch = [c for c in dict.fromkeys(ch) if c.startswith('Sky') or c in ('Netflix', 'Amazon Prime Video', 'BBC One', 'BBC Two')]
            if ch: out.append((day, g.group(1), g.group(2), ch))
    return out

def sky(d, sport, code, label):
    fx = [f for f in d['fixtures'] if f['sport'] == sport and f['state'] == 'pre' and f.get('ko')]
    listed = matched = 0
    try: games = sky_page(code, label)
    except Exception as e: print('tv', sport, 'skipped:', type(e).__name__); return
    for f in fx: f.pop('tv', None)
    for day, away, home, ch in games:
        listed += 1
        for f in fx:
            ukd = datetime.datetime.fromisoformat(f['ko'].replace('Z', '+00:00')).astimezone(ZoneInfo('Europe/London')).date()
            if ukd == day and nick(f['home']) == nick(home) and nick(f['away']) == nick(away): f['tv'] = ch; matched += 1; break
    print('tv', sport, ': games on the Sky page', listed, 'matched to fixtures', matched)

def main(path, write):
    d = json.load(open(path)); today = datetime.date.today(); sky(d, 'nfl', 'nfl-on-sky', 'NFL'); sky(d, 'nba', 'basketball-on-sky', 'NBA')
    for f in d['fixtures']:  # Kazim: every Champions League game is on TNT Sports
        if f['sport'] == 'ucl' and f['state'] == 'pre': f['tv'] = ['TNT Sports']
        elif f['sport'] == 'ucl': f.pop('tv', None)
    fx = [f for f in d['fixtures'] if f['sport'] == 'epl' and f['state'] == 'pre' and today - datetime.timedelta(days=1) <= datetime.date.fromisoformat(f['date']) <= today + datetime.timedelta(days=60)]
    if not fx:
        print('tv: no upcoming Premier League games')
        if write: json.dump(d, open(path, 'w'), ensure_ascii=False, indent=1)
        return
    evs = [e for e in events((today - datetime.timedelta(days=1)).isoformat(), (today + datetime.timedelta(days=60)).isoformat())
           if (e.get('contentReference') or {}).get('type') == 'SDP_FOOTBALL_MATCH']
    ids = [str(e['contentReference']['id']) for e in evs]; chans = {}
    for i in range(0, len(ids), 20):
        for m in get('match-events', sportDataId=','.join(ids[i:i + 20]), countryCodes='GB', pageSize=100).get('content', []):
            names = []
            for ch in m.get('channels', []):
                kinds = {t['name'] for t in ch['info'].get('channelTypes', [])}
                if kinds and kinds <= {'Radio'}: continue  # radio is not TV
                n = ch['info'].get('name', '').strip()
                if n and 'radio' not in n.lower() and n not in names: names.append(n)
            chans[str((m.get('contentReference') or {}).get('id'))] = names
    found = listed = 0
    for f in fx:
        hit = None
        for e in evs:
            kd = datetime.datetime.fromisoformat(e['startDateTime'].replace('Z', '+00:00')).date()
            if abs((kd - datetime.date.fromisoformat(f['date'])).days) <= 1 and norm(f['home']) in norm(e['name']) and norm(f['away']) in norm(e['name']): hit = e; break
        if not hit: continue
        found += 1; names = chans.get(str(hit['contentReference']['id']), [])
        if names: f['tv'] = names; listed += 1
        else: f.pop('tv', None)
    for f in d['fixtures']:  # finished or past games carry no channel
        if f.get('tv') and (f['state'] != 'pre' or datetime.date.fromisoformat(f['date']) < today - datetime.timedelta(days=1)): f.pop('tv')
    print('tv: upcoming games', len(fx), 'matched', found, 'with a UK TV channel', listed)
    if write: json.dump(d, open(path, 'w'), ensure_ascii=False, indent=1)
if __name__ == '__main__': main(sys.argv[1], '--write' in sys.argv)
