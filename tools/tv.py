"""UK TV channel for upcoming Premier League games (field tv = list of channel names, empty when none is listed).
Source: the Premier League's own broadcast feed that powers premierleague.com/en/watch-live (UK view, countryCodes=GB).
Only TV channels are kept (radio is dropped); a game with no listed UK channel gets no field. Prints counts only.
Usage: python3 -I tools/tv.py data.json [--write]"""
import sys, json, re, datetime, urllib.request, urllib.parse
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
def main(path, write):
    d = json.load(open(path)); today = datetime.date.today()
    fx = [f for f in d['fixtures'] if f['sport'] == 'epl' and f['state'] == 'pre' and today - datetime.timedelta(days=1) <= datetime.date.fromisoformat(f['date']) <= today + datetime.timedelta(days=60)]
    if not fx: print('tv: no upcoming Premier League games'); return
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
