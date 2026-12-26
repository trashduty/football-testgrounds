# BTB X analytics dashboard

Pages: https://trashduty.github.io/football-testgrounds/x-analytics/

The site uses public post fields only. No credentials, private account analytics, or
private engagement details are written to the site. It reads the current public
branch JSON when hosted on GitHub Pages, with the last deployed copy as fallback.

- Baseline: saved December 2026 historical archive (2,135 unique posts, 1,828,320 impressions).
  Historical coverage may be incomplete; past metric snapshots are not reconstructed.
- GitHub Actions daily at 15:00 UTC (8 AM Arizona), or manual workflow dispatch.
  Reuses the repo's X_BEARER_TOKEN. At most 100 post reads per run (search results plus
  conservatively counted lookup IDs); other X usage and provider prices are separate.
- The collector searches for newly published posts, persisting the search watermark and
  incomplete pagination, then refreshes eligible posts at 24–48h, 72–96h, 7–8d,
  and 30–31d. Older records are retained; latest values reflect the last observation,
  and are not continuously refreshed forever. Precise observed timestamps are stored.
- Partial failures preserve previous data and publish warnings. A failed API call does
  not erase the archive. Missing metrics aren't interpreted as zero.
- Original + quote posts are the default; replies can be examined separately.
  All analysis is descriptive, not causal. Filter to fixed age windows for fairer
  comparisons once snapshots accumulate.

Local preview: run `python -m http.server 8000 --directory docs` and open
http://localhost:8000/x-analytics/. Refresh requires the existing X bearer token:
`python -m x_growth.dashboard --max-posts 100`. Do not commit credentials.

## Topic analysis

The frontend classifies collected text into one primary editorial topic using
the explainable rules and manually reviewed post-ID overrides in
`docs/x-analytics/topics.js`. Unmatched text and missing text are kept separate.
It never guesses from media alone. Topics can be filtered across KPIs, charts,
leaderboard, timing and CSV export. The comparison table keeps all topics visible
for the selected date/post type/format/snapshot, allowing switching with a click.
Small sample categories (fewer than five measured posts) are marked and ranked
below larger ones. Coverage is displayed explicitly; no causal or representative
claim is made about the partially classified archive.

Optional `--backfill-topics` spends only unused capacity within the existing
read cap after new post discovery and due snapshots. It hydrates text of
previously unclassified historical posts, prioritizing newest original/quote
posts first, preserving all stored impression values and snapshot times. If the
API returns no text for a requested historical ID, it records that ID as
unavailable so the optional process will not repeatedly request it. HTTP/network
failures preserve prior data and are retried on later runs.
