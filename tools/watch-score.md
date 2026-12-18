# Watch score method (for the updater)

Run: `python3 -I tools/score.py app/data.json --write [--sports=epl,ucl]` (needs site.api.espn.com allowed).
Covers laliga (esp.1), epl (eng.1), ucl (uefa.champions) and nba. UCL stakes also count an elite-club list and the play-off bubble.
It prints only ids and internal numbers, and writes `rating` 1, 2 or 3 for finished games.

- Stakes (40%), known before kick-off: table positions (La Liga) or win % (NBA), derbies and rivalries, title or relegation clashes, national TV (NBA).
- Drama (60%): La Liga from goal times, lead changes, late goals, margin, red cards, penalties, underdog not losing. NBA from play-by-play: final margin, within 5 in the last 2 minutes, overtime, lead changes, biggest deficit overcome, 40-point games, blowouts lose points.
- Each sport's finished games are ranked together: top ~20% = 3 (🔥), bottom ~30% = 1 (😴), rest = 2 (🍿).
- Stakes of 60+ never get 1.
- `score` 1-10 is spread by rank inside each band: 😴 2-4, 🍿 5-7, 🔥 8-10 (so big games are never below 5). It is stored as a number only.
- Never print, store or commit results, reasons or scores.
