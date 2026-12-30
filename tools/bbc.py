"""BBC iPlayer Premier League group page as a second, link-only EPL source. Reads the page's own embedded data (UK content, public).
Only the programme id and release time are ever kept; BBC titles and descriptions are read in memory for matching and never
stored, printed or logged. Usage in code: bbc.fetch() -> list of episodes (private), bbc.match(ep, fixture) -> bool."""
import re, json, urllib.request, datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import find as F
URL = 'https://www.bbc.co.uk/iplayer/group/m002hrg6'
UA = 'Mozilla/5.0 (compatible; personal-highlights-checker)'

def fetch(url=URL):
    h = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30).read().decode('utf8', 'ignore')
    for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.S):
        s = m.group(1)
        if '__IPLAYER_REDUX_STATE__' in s:
            d = json.loads(s[s.index('{'):s.rindex('}') + 1]); break
    else:
        raise SystemExit('BBC page data not found')
    eps = []
    def find(o):
        if isinstance(o, dict):
            if o.get('type') == 'episode' and o.get('id'): eps.append(o)
            for v in o.values(): find(v)
        elif isinstance(o, list):
            for v in o: find(v)
    find(d)
    out = {}
    for e in eps:
        text = ' '.join(str(x) for x in (e.get('title'), e.get('subtitle'), e.get('editorial_title'), (e.get('synopses') or {}).get('small')) if x)
        out[e['id']] = {'id': e['id'], 'pub': e.get('release_date_time', ''), 'text': text, 'len': dur((e.get('versions') or [{}])[0])}
    return list(out.values())

def dur(version):
    """Length in seconds from BBC's own duration text ('10 mins', '1h 10m'). Whole minutes only; 0 if not given."""
    t = str((version.get('duration') or {}).get('text', ''))
    h = re.search(r'(\d+)\s*h', t); m = re.search(r'(\d+)\s*m', t)
    return (int(h.group(1)) * 3600 if h else 0) + (int(m.group(1)) * 60 if m else 0)

def match(ep, f):
    """Both clubs named in the programme text and released 0-3 days after the game's date."""
    if not ep['pub']: return False
    d0 = datetime.date.fromisoformat(f['date']); pub = datetime.date.fromisoformat(ep['pub'][:10])
    if not (d0 <= pub <= d0 + datetime.timedelta(days=3)): return False
    F.d_sport = f['sport']
    return F.has(ep['text'], f['home']) and F.has(ep['text'], f['away'])

def available(pid):
    """Is the episode page still there? Counts only; nothing from the page is kept."""
    try:
        h = urllib.request.urlopen(urllib.request.Request('https://www.bbc.co.uk/iplayer/episode/' + pid, headers={'User-Agent': UA}), timeout=30).read().decode('utf8', 'ignore')
    except Exception:
        return False
    return not re.search(r'no longer available|not available|has expired', h, re.I)

def link(fixtures):
    """Set fixture['ext'] = [{'src': 'BBC iPlayer', 'url': ...}] for EPL games from the last 14 days. Returns (added, kept, dropped)."""
    eps = fetch(); today = datetime.date.today(); added = kept = dropped = 0
    for f in fixtures:
        if f['sport'] != 'epl' or f['state'] != 'done': continue
        if (today - datetime.date.fromisoformat(f['date'])).days > 14: continue
        hits = sorted((e for e in eps if match(e, f)), key=lambda e: e['pub'], reverse=True)
        old = [x for x in (f.get('ext') or []) if x.get('src') != 'YouTube']; yt = [x for x in (f.get('ext') or []) if x.get('src') == 'YouTube']
        if hits:
            new = [{'src': 'BBC iPlayer', 'url': 'https://www.bbc.co.uk/iplayer/episode/' + hits[0]['id'], 'len': hits[0]['len']}]
            added += 0 if new == old else 1; kept += 1 if new == old else 0; f['ext'] = new + yt
        elif old:
            if available(old[0]['url'].rsplit('/', 1)[-1]): kept += 1
            else:
                if yt: f['ext'] = yt
                else: del f['ext']
                dropped += 1
    return added, kept, dropped


MOTD_URL = 'https://www.bbc.co.uk/iplayer/episodes/b007t9y1/match-of-the-day'

def motd(old=None):
    """Match of the Day episodes as [{url, len, date, expires}], newest first. Finished episodes still available, plus the one airing now (live: true).
    Read: id, length text, the broadcast date shown on the page and the availability end time. Titles and descriptions are never kept."""
    h = urllib.request.urlopen(urllib.request.Request(MOTD_URL, headers={'User-Agent': UA}), timeout=30).read().decode('utf8', 'ignore')
    for m in re.finditer(r'<script[^>]*>(.*?)</script>', h, re.S):
        if '__IPLAYER_REDUX_STATE__' in m.group(1):
            s = m.group(1); d = json.loads(s[s.index('{'):s.rindex('}') + 1]); break
    else:
        raise SystemExit('BBC page data not found')
    now = datetime.datetime.now(datetime.timezone.utc); out = {}
    for x in (old or []): out[x['url']] = x
    for r in d['entities']['results']:
        e = r['episode']
        v = (e.get('versions') or [{}])[0]
        dm = re.fullmatch(r'(\d\d)/(\d\d)/(\d{4})', str((e.get('subtitle') or {}).get('default', '')).strip())
        end = str((v.get('availability') or {}).get('end', ''))
        if not dm or not end: continue
        out['https://www.bbc.co.uk/iplayer/episode/' + e['id']] = {'url': 'https://www.bbc.co.uk/iplayer/episode/' + e['id'], 'len': dur(v),
            'date': f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}", 'expires': end[:10], 'end': end, **({'live': True} if e.get('live') else {})}
    seen_live = {u for u, x in out.items() if x.get('live') and 'end' in x}
    for u, x in out.items():
        if x.get('live') and u not in seen_live: x.pop('live')  # an old live flag is cleared once the page no longer says live
    def alive(x):
        e = x.get('end') or (x['expires'] if len(x['expires']) > 10 else x['expires'] + 'T23:59:59Z')
        t = datetime.datetime.fromisoformat(e.replace('Z', '+00:00'))
        return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)) > now
    keep = [{'url': x['url'], 'len': x['len'], 'date': x['date'], 'expires': x['expires'][:10], **({'live': True, **({'end': x['end']} if x.get('end') else {})} if x.get('live') else {})} for x in out.values() if alive(x)]
    return sorted(keep, key=lambda x: x['date'], reverse=True)


SCHED = {'BBC One': 'p00fzl6p', 'BBC Two': 'p00fzl97'}  # BBC One London and BBC Two England schedule pages (BBC robots.txt allows /schedules)
MOTD_SERIES = 'b007t9y1'

def schedule(days=8):
    """Upcoming first airings of Match of the Day as [{date, start, ch}], from the BBC's own schedule pages (read-only, public).
    date = the programme's own date, start = UTC start time, ch = BBC One or BBC Two. Repeats are skipped (a first airing has the
    programme's date equal to the UK date it starts on). Only times and the channel are kept, never titles or descriptions."""
    from zoneinfo import ZoneInfo
    uk = ZoneInfo('Europe/London'); today = datetime.date.today(); out = {}
    for ch, sid in SCHED.items():
        for n in range(days):
            day = today + datetime.timedelta(days=n)
            h = urllib.request.urlopen(urllib.request.Request(f'https://www.bbc.co.uk/schedules/{sid}/{day:%Y/%m/%d}', headers={'User-Agent': UA}), timeout=30).read().decode('utf8', 'ignore')
            for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
                try: g = json.loads(m.group(1)).get('@graph') or []
                except ValueError: continue
                for e in g:
                    if (e.get('partOfSeries') or {}).get('identifier') != MOTD_SERIES: continue
                    st = datetime.datetime.fromisoformat(e['publication']['startDate']).astimezone(datetime.timezone.utc)
                    if e.get('name') != st.astimezone(uk).strftime('%d/%m/%Y'): continue
                    out[(st.isoformat(), ch)] = {'date': st.astimezone(uk).strftime('%Y-%m-%d'), 'start': st.strftime('%Y-%m-%dT%H:%MZ'), 'ch': ch}
    return sorted(out.values(), key=lambda x: x['start'])
