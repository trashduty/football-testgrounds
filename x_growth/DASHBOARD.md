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


## Audience insights

Open `docs/x-analytics/audience.html` via the dashboard navigation. The separate
`x-audience-insights.yml` workflow runs monthly at 15:23 UTC on the 28th,
with manual dispatch and a one-time initial workflow-file push. It defaults to
the existing bearer token (explicit BTB handle lookup) and a strict
2,000-follower-read cap plus one account lookup. Manual dispatch can opt into
OAuth1 authentication if the authenticated account matches BTB, or lower the cap. Standard follower reads can cost up to
$20 per 2,000 reads; owned-read eligibility may lower that to $2, excluding the
account lookup. Check the X developer console for actual charges.

Only aggregate geography is committed in `audience.json`; no individual
profile records, names, raw locations or IDs. Incomplete pagination is labeled
as capped, not a representative sample. State-only locations in split time
zones remain unknown unless a known city disambiguates. Location matching is
conservative and not exhaustive. Metro groups below three are suppressed.
The timing page reuses existing public post data, with mature latest observations as default while fixed-age coverage builds; selectable 24–48-hour and other fixed-age snapshots, sample-size checks, and topic/format/day filters.
It does not estimate missing first-hour metrics or engaged-follower geography.

## Follower count history

The Audience Insights page includes a chart of actual daily account totals,
net change versus 1/7/30 exact calendar days before the latest observation,
net growth since baseline, and a full-history CSV download. The existing daily
8 AM Arizona workflow performs at most one separate account lookup (not a
follower-list scan), skips days with an existing measured count, and preserves
previous data during failed lookups. The initial baseline comes from the actual
reported follower total in the monthly geography snapshot, not the number of
profiles scanned. Missing comparison dates are not estimated or treated as zero.
The history begins December 28, 2026; earlier follower counts are not known.
At standard user-read pricing this costs approximately $0.01/day in addition
to the existing post metrics budget; check actual X billing in the developer console.
