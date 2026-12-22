# BTB Bad Beat Tracker (phases 1–4)

Independent from BTB's production pricing and X publishing. Uses the existing
`ODDS_API_KEY`, `CFBD_API_KEY`, and root `CFB Teams Full Crosswalk.csv`.
NFL schedules and play-by-play come from nflverse through nflreadpy; college
games and plays come directly from the same CFBD API used by cfbfastR.

## First real-data pilot (manual)
1. GitHub → Actions → **BTB Bad Beat Tracker** → Run workflow.
2. Choose the default branch, sport = both, start = 2026-12-17,
   end = 2026-12-21, season = 2026, max credits = 1500.
   Change dates if testing a different slate. This is a spending limit, not
   an expected charge; only unique timestamp requests and retries cost credits.
3. Open the artifact `btb-bad-beat-results` or inspect `Bad_Beats/Data/`.
   Inspect game_quality.csv (particularly missing and review rows) and manually
   verify representative reversals against independent box scores and odds.
4. For backfill, run one week at a time with explicit start/end/season and enough
   credits. Existing closing rows and events are upserted, not appended blindly.
5. After satisfactory live validation, enable the schedule via Settings →
   Secrets and variables → Actions → Variables, new repository variable
   `BAD_BEAT_AUTO_ENABLED` = `true`. Runs twice hourly at :12 and :42 UTC,
   including bowl/playoff weeks. GitHub schedules can be delayed. The rolling
   three-day lookback catches most data delays; explicitly backfill older gaps.

## Closing-line definition
- Historical NFL and NCAAF sport-level snapshots, requested one second before
  scheduled kickoff. Grouped automatically by identical sport/kickoff request
  via an in-run cache. Each two-market request uses approximately 20 credits for
  up to ten requested bookmakers. The actual usage header is recorded in logs.
- Both outcome prices and the exact available point are retained for each
  selected sportsbook. Line sign is **home-team perspective** for spreads,
  **Over threshold** for totals. Opposite home/away designations in the odds
  feed are explicitly reversed. No averaged fractional lines or fuzzy matches.
- Snapshot and quote update must be strictly earlier than both recorded kickoff
  timestamps. Query earlier snapshots (5, 10, 20, 30 minutes back) if a market
  is missing. A snapshot older than 15 minutes is considered stale for primary
  output; up to 35 minutes retained for investigation.
- Reference per market: fresh Circa, then DraftKings, then FanDuel, then other
  configured books. A fresh alternative precedes stale Circa. All available
  matched sportsbook lines from the requested snapshots are retained.
- API snapshots are approximately five-minute resolution, not exact final ticks.
  Historical gaps may be real (e.g. no FBS/FCS market). Missing markets retry
  after two hours; successful dual-market captures are persisted and not repulled.
  API errors surface in run_summary.json without printing credentials.
- Odds are pulled after scheduled kickoff + five minutes even before final,
  so final-score analysis need not wait for another odds request. No moneyline
  or in-game data is requested.

## Output
- closing_lines.csv: unique sport/game/book/market records.
- bad_beat_events.csv: every threshold transition by game/book/market/play.
- game_quality.csv: all encountered scheduled games after kickoff, including
  completed games with zero reversals; status, data gaps, book counts, official
  final and halftime and two-minute score (where safely available).
- latest_bad_beats.csv: reference-book final-outcome reversals in regulation Q4
  in requested date range, only when both markets and validated PBP are present.
  Includes push transitions; classification explicitly distinguishes them.
- run_summary.json: coverage counts, API credit estimate and errors.
- Scores are stored home-away. WIN/LOSS/PUSH is home ATS or Over result.
  Negative final_margin means home ATS/Over lost; positive means won.
  A single matchup can have both a spread and a total event.

## Accuracy and limits
- Uses full-game, post-play score states, not just score at 2:00 and final.
  Changes in the last 120 seconds of Q4 are recorded independently, including
  TD and extra point, and multiple reversals in the same market.
- nflverse and CFBD clocks are typically recorded at play start, not the exact
  instant points hit the scoreboard. If a scoring play starts above 2:00 and
  the next recorded play starts at/below 2:00, record it as BOUNDARY_REVIEW,
  leave the two-minute score blank, and exclude it from primary output.
- OT changes are separate (window=OT); regulation results that reverse again
  in overtime remain in the event ledger but are not final reversals.
- Duplicate play IDs, inconsistent periods/clocks, decreasing scores, missing
  Q4 coverage and final-score mismatch are rejected for manual review; CFBD
  halftime is cross-checked against the official first two quarter scores.
  Missing/ambiguous team or game matches are never guessed.
- An unavailable source can delay results; previous validated events are
  retained in the master ledger but excluded from latest output if current
  game status is not ready. The workflow reports errors while keeping partial
  results. CFBD and NFL data availability may vary, especially immediately
  after completion. No live data validation has been assumed.
- Initial schedule is disabled via repository variable until the pilot is
  reviewed. No X auto-posting, graphics, or model changes.

## Local execution
```shell
pip install -r Bad_Beats/requirements.txt
python -m unittest discover -s Bad_Beats/tests -v
python Bad_Beats/tracker.py --start 2026-12-17 --end 2026-12-21 --season 2026 --max-credits 1500
```

Set keys in your environment, not files. `--data-dir` can isolate a dry-run
output directory (live odds still consume credits). `--force-retry` bypasses
cooldown for explicitly retried incomplete markets. For complete lines, use
a separate data-dir to requote independently. 
