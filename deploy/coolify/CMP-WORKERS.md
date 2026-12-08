# CMP production recurring work

Owner: CMP maintainers; host monitor: machine-management operators. Exactly one
Coolify scheduled task owns each of outbox/health/reminders on contabo-a. All target the stable `web` container of service
`cmp-staging` (`avcfd5kwb7cj9r1tx4ygjs6v`), using the current immutable app
image and verified Relay configuration. The public rolling web application is
not a scheduler target: Coolify rejects scheduled application tasks while two
replicas overlap. PostgreSQL session
advisory locks fence overlaps across replicas and releases. No additional
host scheduler executes these jobs. Scoring runs in the always-on `worker`
service (see "Scoring worker" below), not in a scheduled task.

| Job | Coolify task UUID | Command | Cadence |
| --- | --- | --- | --- |
| outbox | 1uyereuryah2gkppequp4vjn | python manage.py run_cmp_job outbox | every minute |
| health | hhxzn2v587ml3a0tw87xbx79 | python manage.py run_cmp_job health | every five minutes |
| reminders | qj3p3gksnxr74mvtqofqdm0k | python manage.py run_cmp_job reminders | daily 09:00 UTC |
| scoring | — (always-on `worker` service) | python manage.py run_cmp_job scoring | continuous loop, 5s interval |
| digest | — (piggybacked on outbox) | maybe_send_scheduled_digest() inside process_datamailer_outbox | once per Europe/Berlin day after 09:00 Berlin |
| genmedia | — (removed; approvals are manual via cadmin review or the API until the hetzner batch script lands) | — | — |

The digest needs no Coolify task: the minutely outbox tick in the stable
container sends at most one digest per Europe/Berlin date (07:00 UTC in
summer CEST, 08:00 UTC in winter CET — "around 09:00 Berlin" both ways),
covering the previous 24h of registrations grouped by course. One
`RegistrationDigestSend` row per Berlin date plus stable per-date Relay
idempotency keys make it idempotent across restarts and rolling overlap.
Zero registrations in the window means no email (a `skipped_empty` row is
recorded). Digest failures never block the outbox; they retry on the next
minute tick. Manual trigger: `python manage.py send_registration_digest`
(`--dry-run` prints without sending; `--force` resends with the same keys).

The genmedia evening bulk approval was removed: it piggybacked on the
minutely outbox tick and is replaced by an explicit hetzner cron batch
script (pull pending via the API, approve via the API so Relay sends the
normal decision emails, then a plain-email CSV summary to Nebius/Alexey).
Until that script lands, genmedia approvals are manual via cadmin review.
Approval still stops at 2000 registrations for the campaign course
(enforced by the batch). The staff-only cadmin preview
(`registrations/<slug>/genmedia-preview/`, manual CSV download) is
unchanged.

Business timezone is explicitly UTC, including reminder selection; no DST
shift. Coolify server timezone must remain UTC. A failed or missed reminder
run is alerted, never automatically replayed with an old `--now` value.
Successful stable reminder keys are skipped locally; ambiguous crash outcomes
retry with the same Relay member idempotency keys. Relay owns durable mail
transport, not CMP recipient selection.

Outbox retries preserve payloads and downstream idempotency keys. After a crash,
processing rows older than 240 seconds are eligible again. The per-event session
lock remains held throughout transport, so a slow live process cannot be
reclaimed by another runner. Process death releases that database lock.
Missing Relay configuration fails the command before changing queued work.
Do not reset FAILED/DEAD rows automatically. Review stale recipient snapshots
against current enrollment state and review score publications for intended
send semantics. Rebuild current sync work rather than replaying stale snapshots.

Historical reminder audit failures are evidence, not a replay queue. Inspect
current deadline windows using `send_deadline_reminders --dry-run`; never pass
historical `--now` values in production as a catch-up shortcut. Preserve audit
and failed rows for owner disposition.

Bulk member upserts and transient reminder sends share a per-client pace of
one request start per 1.25 seconds (at most 240 starts per five minutes),
leaving headroom under Relay's 300/5m per-IP edge limit. Bodies remain below
7 KiB. The reminder schedule timeout is 1800 seconds; the other jobs retain
300 seconds. A large reminder run can legitimately take over ten minutes.
Partial sends retain the same per-member idempotency keys on recovery; inspect
the current window before retrying. Do not change keys or replay old windows.

`reconcile-cmp-workers.php` is the idempotent schedule definition. Copy it into
the Coolify container, run `php` on the file for a dry run, and add `--apply`
after verifying the image and database migration. It moves existing schedules;
it never creates a second owner. Do not enable old AWS rules.

The web entrypoint remains the migration owner. Scheduled commands never
migrate. For failover, fence the old application before activating a replacement
against the promoted database. Do not activate AWS schedules for failover.

The independent host watchdog `check-workers.sh` runs from `cmp-workers.cron`
every minute, outside Coolify's scheduler. It resolves the stable service
runner container, runs `check_cmp_workers`, and sends alerts through the
Datamailer CLI.
Payload-free alarms cover missing/stale success (outbox 300s, health 900s,
reminders 26h, digest 26h, scoring 600s), failed last attempts, due backlog older than 300s, processing
older than 540s (scoring backlog older than 600s, stuck scoring processing
older than 1800s), application-notification failures, and actionable
approved-without-sent registrations (`application_notifications:approved_without_send`).
Two verified terminal classes are reported only as payload-free `info`
counts in the `check_cmp_workers` JSON and stay in the staff reconciliation
API worklist: Relay-suppressed approvals (terminal `skipped`) and the two
registrations approved by the retired silent genmedia bulk run of
2026-11-03 (no notification row by design). Sending them an approval needs
the course owner's decision; the monitor never sends or replays mail. State under `/var/lib/cmp-worker-monitor` enforces hysteresis
via `CMP_FAIL_THRESHOLD` (default 2 consecutive failing evaluations 60s apart)
to avoid false alarms during container replacement or rolling restarts.
Two minute-spaced evaluations add up to 120s after a breach, plus check time
(45s timeout for the single stable runner). Detection bounds, including that
timeout, are outbox/backlog 465s, health 1065s, and reminders 26h+165s from
last success/due time. Email transport latency is additional. It deduplicates mail
for one hour; recovery sends once. The monitor never runs jobs. Configure overrides
in root-only `/etc/cmp-worker-monitor.env` if the service runner or thresholds change.

The watchdog requires host Python 3 for diagnostic JSON parsing. It retains
only allowlisted alarm labels, the command exit code and a UTC observation time
in `last-check`, syslog (`cmp-workers`), and alarm/recovery message bodies.
Raw stdout/stderr, exception messages, payloads and container names are never
forwarded. Exit 124 identifies the check timeout; `no_runner` and
`container_discovery_failed` distinguish runner discovery from database alarms.
`alarms=unavailable` means no recognized JSON alarm labels were returned; it
does not imply healthy worker state. `last-check` is the latest observation;
syslog and delivered alarm messages preserve earlier failure evidence.

The 2026-11-09 19:09Z alarm recovered at 19:14:10Z (oncall observation).
The earlier watchdog discarded command output, so those generic messages alone
cannot identify the breached check or distinguish a transient job stall from
an execution/discovery failure. No specific failing database row has been
established. Release #252 changed crawler directives and noindex metadata, not
worker execution or API access controls. Scheduled worker commands do not go
through HTTP crawler middleware. Do not attribute the alarm to #252 without
additional evidence. `/api/health/` does not execute `check_cmp_workers`.

Updating the repository script does not update an installed host watchdog.
Any installation must follow the machine-management operator's sanctioned
release process; do not manually access Contabo to install or investigate it.

Recovery: restore the runner/image/configuration, inspect alarm output locally,
verify new success timestamps and oldest-due age, and require monitor recovery.
Do not mute alerts, truncate queues, or reset old reminder windows.

## Scoring worker

Homework/project scoring and peer-review assignment never run inside the web
request: the API (`.../score/`, `.../assign-reviews/`) and cadmin actions
enqueue a `ScoringJob` row and return immediately (API: HTTP 202 with
`job_id` and `poll_url`; cadmin: "queued" message). The same paths serve GET
for job status (`queued`/`processing`/`succeeded`/`failed`).

Execution owns the `worker` service in `docker-compose.dev.yml`,
`docker-compose.staging.yml`, and local `docker-compose.yml`:
`python manage.py run_scoring_worker` drains the queue every 5 seconds,
`restart: unless-stopped`, healthcheck on the `/tmp/scoring-worker-heartbeat`
file (stale after 90s). The image pins (`web.image`, `worker.image`,
`VERSION`) must move together; the GHA pin step and `hetzner-rollout.sh`
replace the image and every VERSION occurrence in all services, and the
deploy verify selects the `web` application by name.

Durability without a Coolify compose edit: the image's `entrypoint.sh`
supervises the same `run_scoring_worker` loop inside the `web` container
whenever the container serves gunicorn traffic and
`CMP_EMBEDDED_SCORING_WORKER` is not `0` (prod web-only compose leaves it
unset, so it defaults to enabled; staging/dev `web` sets it to `0` because
they run the dedicated `worker` service). A normal image deploy therefore
starts scoring on prod even though the prod Coolify compose only defines
`web` — no Coolify UI/API compose edit is required. Running both the
embedded loop and a dedicated worker is safe (singleton `worker_lock` +
idempotent scoring + 10-minute stale reclaim), so adding a `worker` service
later never double-scores.

The deploy step enforces this split in Coolify's stored compose on every
release (`release_target.set_scoring_ownership`): web gets
`CMP_EMBEDDED_SCORING_WORKER: "1"` when the compose has no `worker` service
and `"0"` only when one exists. The value is explicit because the rolling
follower mirrors the private web env to public web and only overwrites keys
it copies. 2026-12-07 incident: at 19:59:05Z an out-of-band edit outside the
repo deploy path added `CMP_EMBEDDED_SCORING_WORKER: '0'` to the web-only
production compose; the follower mirrored it to public web at 20:03:40Z and
the last scoring success was 20:05:16Z. Do not set `0` on web unless a
`worker` service is added in the same edit.

The previous one-time-sync instruction (copy `worker` from
`docker-compose.staging.yml` into the prod Coolify compose) is superseded:
it required a human Coolify edit outside the repo deploy path and left prod
queuing forever until done (2026-10-27 `scoring:success_stale` incident).

Each worker loop iteration runs through `run_cmp_job scoring`, so every
pass records `CmpJobState('scoring')` success (or failure, then the loop
exits and the container restarts) — this is the freshness evidence the
600s monitor requires, including idle passes with an empty queue.

Fallback: `python manage.py run_cmp_job scoring` processes up to 25 pending
jobs (Coolify scheduled-task compatible, singleton via `worker_lock`).
`check_cmp_workers` alarms on stale scoring success (600s), scoring backlog
older than 600s, and stuck scoring processing older than 1800s.

Idempotency: duplicate POSTs while a job is active return the existing job
instead of a new row; the worker claims jobs with row locking and a 10-minute
stale reclaim, serializes per target with `worker_lock`, and re-checks the
terminal state (SC/CO, existing peer reviews) before running, so a retry
after a crash marks "already scored (idempotent skip)" instead of
double-scoring. Scoring itself runs in one atomic transaction.
