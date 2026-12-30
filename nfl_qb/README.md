# NFL QB change monitor

## Master input (main branch)
Edit [nfl_qb_master.csv](nfl_qb_master.csv) to approve the expected starting QB for each team. Seeded from the supplied model output (2026 Week 17). Preserve the exact Team and Qbname formatting needed by the model; update Season and Week when rolling forward. No automation writes this file.

## Runtime outputs
The dedicated **nfl-qb-monitor-state** branch contains nfl_qb/nfl_qb_status.csv, nfl_qb/nfl_qb_alert_history.csv, and durable state.json. It is public, as agreed; do not enter secrets in these files. Do not reset or delete this branch while monitoring is enabled. It is checked out separately and never merged into main. Latest status is an observed news event, not a guarantee that a QB will start.

## Workflow
Runs every ten minutes (UTC cron, Arizona seasonal gate), August through February. GitHub scheduling is best effort, not a real-time SLA. March–July no paid requests. A manual dispatch defaults to test only; choose live to poll in season. Initial live poll looks back 30 minutes. The X recent-search feed is limited to allowlisted national reporters and team accounts, with relevant QB keywords; edit sources.json to add verified team beat reporters. Independent injury-report or nflverse feeds are not implemented yet.

Each X request requests at most 10 posts. The state branch reserves the maximum possible reads before calling X, then refunds unused capacity on success; on error or crash, uncertain reads stay counted. Cap: 200 returned or reserved posts per UTC day, no author/media expansion, so up to $1/day in standard X post reads, excluding AI. A final remainder below 10 cannot be used. Backlogs use bounded windows and pagination. No X posting. The cap covers this workflow only, not other X pipelines.

Uses existing X_BEARER_TOKEN, OPENAI_API_KEY, GMAIL_USERNAME, GMAIL_APP_PASSWORD. Default recipient is the existing BTB email (bullytheboard@gmail.com); set repository variable QB_EMAIL_TO to override. Email is sent only for high and medium events. Low events are logged, and routine updates cannot downgrade a confirmed decision. Emails carry the model assumption and news link, and never change the master. If email fails the pending alert is retained; a crash after SMTP acceptance can occasionally cause a duplicate email.

News classification uses OpenAI and requires source text evidence; it can still miss or misclassify news. Source coverage and model-input reconciliation should be validated before making this part of an automated release gate. Never assume no alert means the starter is confirmed. All workflow assumptions and alert records are public on GitHub.

## Reliability and email check
The monitor sends a one-time clearly labeled email channel test on its first live run of this version. State records SMTP acceptance, which is not proof of inbox delivery. If OpenAI returns an error (including HTTP 429), the monitor switches to conservative keyword-based medium-priority manual-review alerts and retries AI after one hour. These are unverified candidates, not confirmed starter changes; coverage is reduced. The X read reservation is reconciled normally even when AI is unavailable. Missing or failed SMTP credentials still require attention. Check classification_mode and email_test_delivered_at in state.json.
