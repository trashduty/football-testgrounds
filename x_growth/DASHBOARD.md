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
