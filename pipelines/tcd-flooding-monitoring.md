---
content_type: pipeline
name: tcd-flooding-monitoring
type: monitoring
status: live
deployment:
  platform: databricks
  resource_group: null
  jobs:
    - { name: "TCD Flood Monitoring (bundle tcd_flood_monitoring)", ref: "dbx:496653473007283", schedule: "0 0 20 * * ? (daily 20:00 UTC)", status: live }
    - { name: "Monitor flooding (legacy GHA)", ref: ".github/workflows/monitoring.yml", schedule: "workflow_dispatch only since 2026-09-24 (cron removed by #20)", status: retired }
inputs:
  - "CDS/EWDS cems-glofas-forecast (GloFAS v4 ensemble perturbed forecasts, version_4_0 / version_4_0_legacy by issue date, leads 1-14 d; GRIB checked for v4) at the N'Djamena station on the Chari"
outputs:
  - "DB projects.pa_aa_tcd_flooding_monitoring (DEV — data_stage=dev; per-run ensemble-mean forecast rows)"
  - "blob projects/pa-aa-tcd-flooding/monitoring/{date}_{activated}.png (DEV; the chart embedded in the informational email)"
  - "Emails: Listmonk again since 2026-09-28 (normal cadence; Listmonk runs on the prod DB since 2026-09-25). 2026-09-25→28 stop-gap, kept as opt-in escape hatch (email_backend=ses): direct SES/SMTP (EMAIL_BACKEND=ses, src/ses_mail.py) to Tristan, Zack, Leonardo, Hannah (test_email=true -> Tristan only), informational email EVERY DAY (ALWAYS_EMAIL=true); readiness/action emails on activation. Listmonk (code default) is down with the dev DB: lists info 111 / trigger 112 / test 5"
dependencies:
  - "ocha-stratus, cfgrib/eccodes (GRIB decoding), ocha-relay (Listmonk client, unused while EMAIL_BACKEND=ses)"
  - "job params (bundle prod target): stage=prod (real recipients), data_stage=dev (DB/blob plane over the dev private endpoint; dsci secret DSCI_AZ_DB_DEV_HOST = private IP), email_backend=listmonk (was ses 2026-09-25→28), always_email=false (was true), test_email=false; SES creds DSCI_AWS_EMAIL_* via spark_env_vars; CDSAPI_URL overridden to EWDS in the wrapper (the compute policy fixes it to plain CDS)"
downstream:
  - "The four named recipients (SES); Listmonk info/trigger lists once Listmonk is back"
depends_on: [listmonk]
source_repo: ocha-dap/pa-aa-tcd-flooding
source_branch: main
source_sha: main@2026-09-25 (post #21)
code_ref:
  - databricks.yml
  - databricks/run_task.py
  - pipelines/check_forecasts.py
  - pipelines/save_plots.py
  - pipelines/send_emails.py
  - src/monitoring/etl.py
  - src/monitoring/plot.py
  - src/constants.py
  - src/ses_mail.py
extra:
  framework: "frameworks/tcd-flooding/2025-07-31.md — trigger definitions and provenance live there; this page is the ops runbook"
  cutover_2026_09: "2026-09-24: the daily GHA cron moved to a Databricks bundle job (#20, repos-02). 2026-09-25: DATA_STAGE split from STAGE (#19/#21) — the job keeps STAGE=prod for live recipients but reads/writes the DEV DB+blob (the dev server lost public access on 2026-09-22 but Databricks reaches it over its private endpoint; prod has no `projects` schema and only chdadmin / an Entra admin can create one), and emails go out via SES daily while Listmonk is down. Undo = email_backend listmonk, always_email false in the bundle. Test run 1047675586434155 green (SES to Tristan)."
visibility: internal
last_synced: "2026-12-14"
---

# Chad Flooding Monitoring (2025 framework)

> Runbook. Trigger design and provenance: [frameworks/tcd-flooding/2025-07-31](../frameworks/tcd-flooding/2025-07-31.md). Sibling of [nga-flooding-monitoring](nga-flooding-monitoring.md) (same code shape; the NGA repo was templated from this one).

## One-liner

*One daily Databricks job evaluates the Chad AA riverine trigger — GloFAS ensemble-mean discharge at N'Djamena against the readiness (≤14 d lead) and action (≤10 d lead) thresholds — and emails a French-language status update.*

## Jobs & schedule

| job | ref | schedule | status |
|---|---|---|---|
| TCD Flood Monitoring (Databricks bundle `tcd_flood_monitoring`) | `dbx:496653473007283` | `0 0 20 * * ?` UTC | live since 2026-09-24 — tasks check_forecasts → save_plots → send_emails via `databricks/run_task.py`; `on_failure` → tristan.downing@un.org |
| Monitor flooding (GHA) | `.github/workflows/monitoring.yml` | `workflow_dispatch` only | retired 2026-09-24 (cron removed by #20); GHA runners cannot reach the dev DB any more anyway |

**Since 2026-09-25 (PRs #19/#21):** the bundle's prod target runs with `stage=prod` (real recipients) **and `data_stage=dev`** — the DB/blob plane stays on the dev server, reachable from Databricks over its private endpoint. **Update 2026-09-28 (pa-aa-tcd-flooding#22 / ds-aa-nga-flooding#49): back on Listmonk, normal cadence — the rest of this paragraph describes the 2026-09-25→28 stop-gap.** Emails went out by direct SES/SMTP to Tristan, Zack, Leonardo and Hannah, and the informational email is sent **every day** (`ALWAYS_EMAIL=true`) as a heartbeat while Listmonk is down. Ad-hoc: `databricks bundle run tcd_flood_monitoring -t prod -p DEFAULT --params test_email=true` (Tristan only). Undo when Listmonk is back: `email_backend: listmonk`, `always_email: "false"` in `databricks.yml`.

## Steps

1. `check_forecasts.py` — download the newest GloFAS v4 ensemble forecast issue EWDS lists, at most 7 days before the monitoring date (`version_4_0` up to the 8 Dec 2026 issue, `version_4_0_legacy` from 9 Dec; leads 1–14 d from its issue date, which the emails and chart give) for the N'Djamena point into the DEV `projects` blob (downloaded again on every run: `overwrite = True`), decode with cfgrib, write the ensemble-mean rows to `projects.pa_aa_tcd_flooding_monitoring` (DEV).
2. `save_plots.py` — HDX-styled forecast chart to `projects/pa-aa-tcd-flooding/monitoring/{date}_{activated}.png` (DEV blob).
3. `send_emails.py` — `etl.check_results`: **action** = ensemble mean ≥ 4 542 m³/s at lead 0–10 d; **readiness** = ≥ 4 542 at lead 0–14 d; **warning** = ≥ 3 500 (advisory only). Sends: one email per activation type (readiness/action templates) plus the informational email (with the chart). Normal cadence = activations, warnings, Mondays, or test mode; **currently every day** (`ALWAYS_EMAIL`).

## Failure modes & debugging

- **`GlofasVersionError: ... GRIB generatingProcessIdentifier [42], expected only 41`** = EWDS returned GloFAS v5 for a v4 request (`etl.check_glofas_v4` reads every GRIB message before the blob upload; ecCodes: 41 = GloFAS v4.0, 42 = v5.0; it also checks the issue date and 50 × 14 messages). Until EWDS's notice of 14 Dec 2026, a `version_4_0` request for an issue after 8 Dec returned the v5 file; v4 issues from 9 Dec are now the separate `version_4_0_legacy` series (produced for 10 months after the v5 release), which `etl.glofas_v4_system_version` requests by issue date. The legacy series is published a few days late, so the run uses the newest listed v4 issue at most 7 days old (`etl.fetch_latest_v4_forecast`, `GLOFAS_FORECAST_MAX_AGE_DAYS`; decided 14 Dec 2026), with the action (0–10 d) and readiness (0–14 d) windows counted from that issue's date. A rerun that saves a different issue (newer, or older after a fallback) leaves the first issue's other valid dates in the table (the upsert key has no issue date); `etl.get_database_forecast` keeps, per forecast source, the issue with the most rows, which is the one saved last. `NoRecentForecastError` = no v4 issue listed in that week. The thresholds are calibrated on v4, so the run fails on purpose whenever no v4 forecast is available (the trigger has no other source). Same check in ds-aa-nga-flooding. New-form GRIBs need `eccodes==2.47.0` (2.42 raises `KeyError: 'gridType'`), and `databricks/run_task.py` drops `OPENSSL_FORCE_FIPS_MODE` for it; `check_forecasts.py` ends with `os._exit(0)` because the 2.47 wheels can segfault at interpreter teardown (exit 139) after a successful run, as in ds-aa-nga-flooding.
- **EWDS job fails with `MultiAdaptorNoDataError`** = the request matched no data. A listed issue that fails this way falls back to the next older listed issue (two at most); if that fails too, the run crashes (no wait-and-retry like SOM).
- **`TimeoutError: request ... not ready after 60 min`** (or `no time left to try ...`) = EWDS did not serve the forecast within `EWDS_FORECAST_MAX_WAIT_MIN` (60 min, one deadline for all the issues tried; added 14 Dec 2026 after the 25 Nov run waited 18.5 h with no cap). The request is deleted on EWDS and the run fails; a normal night's `check_forecasts` takes 12–28 min. Rerun later, or set the env var higher for a one-off run. A request EWDS can never serve fails the same way. Re-run later with `--params monitoring_date=YYYY-MM-DD`. A 400 "invalid combination" at submission means the request does not fit the dataset's current form (the 9 Dec 2026 old-form requests failed this way).
- **`save_plots` / `send_emails` find no rows for the day**: before pa-aa-tcd-flooding#25, each task took its own `datetime.today()`, so a run whose EWDS fetch crossed midnight UTC looked up the next day. That broke the NGA riverine job on 2026-11-05; see [nga-flooding-monitoring](nga-flooding-monitoring.md). #25 defaults `monitoring_date` to `{{job.start_time.iso_date}}`, one UTC date per run, and the deploy needs `bundle deploy -t prod`. On a repair-run, pass `monitoring_date` explicitly.
- **`relation projects.pa_aa_tcd_flooding_monitoring does not exist` / connection timeout**: the job is not on the dev data plane — check `data_stage` in the deployed job and the `dsci` secret `DSCI_AZ_DB_DEV_HOST` (must be the dev private IP), see [database.md](../infrastructure/database.md).
- **No email although the run is green**: `ALWAYS_EMAIL` unset and no activation/warning/Monday — expected; or `EMAIL_BACKEND=listmonk` while Listmonk is down (the send task fails, not silently).
