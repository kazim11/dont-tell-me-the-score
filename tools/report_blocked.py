"""Which sources hit error 150 / blocked on Kazim's UK device. Prints counts per channel only (no titles).
Usage: python3 -I report_blocked.py data.json   (reads uk_blocked.json)"""
import sys, json, os, collections
here = os.path.dirname(os.path.abspath(__file__))
bad = set(json.load(open(os.path.join(here, 'uk_blocked.json'))))
d = json.load(open(sys.argv[1])); tot, hit = collections.Counter(), collections.Counter()
for f in d['fixtures']:
    for e in f.get('vids', []):
        k = (f['sport'], e['src']); tot[k] += 1; hit[k] += e['id'] in bad
for k in sorted(tot): print(f"{k[0]:7} {k[1]:28} blocked {hit[k]:3} of {tot[k]}")
