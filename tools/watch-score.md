# Watch score method (for the updater)

Run: `python3 -I tools/score.py app/data.json --write [--sports=epl,ucl]` (needs site.api.espn.com allowed).
Covers laliga (esp.1), epl (eng.1), ucl (uefa.champions) and nba. UCL stakes also count an elite-club list and the play-off bubble.
It prints only ids and internal numbers, and writes `rating` 1, 2 or 3 for finished games.

- Stakes (40%), known before kick-off: table positions or win %, derbies, title or relegation clashes, national TV, plus club prestige (top clubs, bigger bonus when two meet; NBA marquee teams).
- Drama (60%): goals weigh more (scaled, both sides scoring bonus), late goals, lead changes, red cards, penalties, underdog; blowouts lose a little. Drama is ranked as a percentile within each league so top games do not tie.
- Table gap (26 Dec 2026): the drama also rises when the side far above in the table before kick-off (rebuilt from earlier games, never stored) does not win. Football: scaled by the rank gap, fading in over the first 10 games, bigger for a defeat than a draw; replaces the old 6-place underdog rule. NBA and NFL: same idea with the win-rate gap, defeats only. Script prints only counts per level.
- Each sport's finished games are ranked together: top ~20% = 3 (🔥), bottom ~30% = 1 (😴), rest = 2 (🍿).
- Stakes of 60+ never get 1.
- `score` 1-10 is spread by rank inside each band: 😴 2-4, 🍿 5-7, 🔥 8-10 (so big games are never below 5). It is stored as a number only.
- Never print, store or commit results, reasons or scores.
