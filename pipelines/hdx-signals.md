---
content_type: pipeline
name: hdx-signals
type: monitoring
status: live
deployment:
  platform: github-actions
  resource_group: null
  jobs:
    - { name: "Monitor ACLED conflict", ref: ".github/workflows/monitor_acled_conflict.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor ACAPS Inform Severity", ref: ".github/workflows/monitor_acaps_inform_severity.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor IDMC displacement conflict", ref: ".github/workflows/monitor_idmc_displacement_conflict.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor IDMC displacement disaster", ref: ".github/workflows/monitor_idmc_displacement_disaster.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor IPC food insecurity", ref: ".github/workflows/monitor_ipc_food_insecurity.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor JRC agricultural hotspots", ref: ".github/workflows/monitor_jrc_agricultural_hotspots.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor WFP market monitor", ref: ".github/workflows/monitor_wfp_market_monitor.yaml", schedule: "cron: 0 7 * * 1-5", status: live }
    - { name: "Monitor WHO cholera", ref: ".github/workflows/monitor_who_cholera.yaml", schedule: "on-demand (workflow_dispatch only, no cron)", status: live }
    - { name: "Monitor SEAS5 anomaly", ref: ".github/workflows/monitor_seas5_anomaly.yaml", schedule: "cron: 0 7 6-10 * *", status: live }
    - { name: "Triage Signals", ref: ".github/workflows/triage_signals.yaml", schedule: "on-demand (workflow_dispatch only; push trigger removed 0.6.2.2)", status: live }
    - { name: "Publish pages", ref: ".github/workflows/publish_pages.yaml", schedule: "event: workflow_run after successful Triage Signals (+ workflow_dispatch)", status: live }
    - { name: "Post Slack update", ref: ".github/workflows/post_slack_update.yaml", schedule: "cron: 0 8 * * 1-5", status: live }
    - { name: "Backup Mailchimp audience", ref: ".github/workflows/backup_mailchimp.yaml", schedule: "cron: 0 8 * * 1", status: live }
    - { name: "Run user-analytics", ref: ".github/workflows/user_audience_analysis.yml", schedule: "cron: 0 8 * * 1", status: live }
    - { name: "Check CHANGES.md", ref: ".github/workflows/check_changes.yml", schedule: "event: pull_request to main", status: live }
    - { name: "Test HDX Signals", ref: ".github/workflows/test_signals.yml", schedule: "event: pull_request to main (+ workflow_dispatch)", status: live }
    - { name: "Lint", ref: ".github/workflows/lint.yaml", schedule: "event: push/pull_request to main", status: live }
    - { name: "Update indicator mapping", ref: ".github/workflows/update_indicator_mapping.yml", schedule: "on-demand (workflow_dispatch)", status: live }
    - { name: "Update data dictionary", ref: ".github/workflows/update_data_dictionary.yml", schedule: "on-demand (workflow_dispatch)", status: live }
    - { name: "Update ACLED info", ref: ".github/workflows/update_acled_info.yml", schedule: "on-demand (workflow_dispatch)", status: live }
    - { name: "Update locations data", ref: ".github/workflows/update_locations_data.yml", schedule: "on-demand (workflow_dispatch)", status: live }
inputs:
  - "ACLED API (acleddata.com, OAuth token) — conflict events"
  - "ACAPS INFORM Severity API (api.acaps.org)"
  - "IDMC IDU API (via {idmc} R package) — conflict + disaster displacement"
  - "IPC/CH API (via {ripc} R package, IPC_API_KEY) — food insecurity phase classifications"
  - "JRC Agricultural Hotspots (agricultural-production-hotspots.ec.europa.eu, zipped HTML/timeseries)"
  - "WFP Market Monitor data — provided directly by WFP into the `wfp` blob container (dev stage), not pulled from a public API"
  - "ECMWF SEAS5 seasonal-forecast signal inputs written by `ds-seas5-skill` (`signal_inputs_adm1_latest.parquet`; full history `signal_inputs_adm1.parquet` on first run) in the shared `projects` blob container (dev account)"
  - "WHO AFRO cholera bulletins, pre-scraped by CERF and published to a CERF-hosted CSV link (`CERF_CHOLERA_DATA` env var)"
  - "Azure blob container `hdx-signals` (prod + dev) — static reference assets under `input/` (admin-0 polygons, centroids, cities, locations metadata, HRP list, indicator mapping, data dictionary) produced by the `src-static` scripts"
  - "Mailchimp audience `HDX Signals` — existing subscriber/segment state read during triage and analytics"
outputs:
  - "Azure blob `hdx-signals` container, `output/{indicator_id}/signals.parquet` (+ `/test/` dry-run variant) — staged alert content per indicator"
  - "Azure blob `hdx-signals` container, `output/signals.parquet` — approved/triaged Signals dataset, the source pushed to HDX"
  - "HDX dataset `hdx-signals` (via repository_dispatch webhook to `OCHA-DAP/hdx-signals-alerts`, which pulls from Azure and pushes to HDX — no data leaves Azure via this repo directly)"
  - "`output/hdx_signals_latest3.csv` — repo-committed (not Azure) rolling window of the latest 3 approved signals for the HDX homepage; updated by `update_homepage_signals()` on triage approval and merged via an auto-opened PR (new since 0.6.1.0)"
  - "Mailchimp campaigns/templates/images in the `HDX Signals` audience — drafted on signal generation, sent on triage approval"
  - "Slack notifications to `hdx-signals-bot` (and `hdx-signals-bot-testing`) channels — daily run-status + signal-generated updates"
  - "GitHub Pages site (`_site`, built by `src/pages/build_pages.R`) with the `seas5_anomaly` signals of all locations — front page + `seas5_anomaly/YYYY-MM/ISO3.html`, rebuilt after each triage"
  - "indicator mapping / data dictionary parquet, ACLED/locations/HRP reference assets — blob-published static assets (`src-static`)"
dependencies:
  - "R + {box} for module structure, {renv} for package management (not the team's Python stack)"
  - "own Azure Blob client (`src/utils/cloud_storage.R`, {AzureStor}) — bespoke to this repo, not `ocha-stratus`"
  - "own Mailchimp REST client (`src/email/mailchimp/*.R`, {httr2}) — bespoke to this repo, not `ocha-relay`/Listmonk or the Python `ocha-mailchimp` library"
  - "{ripc} R package — IPC API client"
  - "{idmc} R package — IDMC IDU client"
  - "Azure OpenAI (`AzureOpenAI` client, deployment `gpt-5`, chat completions) via `{reticulate}` → `src/python_scripts/azure_script.py` — AI-generated summary text for signal emails (no plain-OpenAI code path)"
  - "`ocha-dap/hdx-signals-actions@v3` — shared composite GitHub Action that provisions the R/renv environment for every workflow in this repo"
  - "`OCHA-DAP/hdx-signals-alerts` — downstream repo/pipeline that actually pushes the Azure output to the HDX platform, triggered via `repository_dispatch`"
  - "GHA secrets (all 21 wired in workflows): `DSCI_AZ_BLOB_PROD_SAS_WRITE`, `DSCI_AZ_BLOB_DEV_SAS_WRITE`, `MAILCHIMP_API_KEY`, `HS_HDX_BEARER`, `HS_SLACK_URL`, `GH_TOKEN`, `GITHUB_TOKEN` (auto token, used only by the homepage-signals PR step), `OPENAI_API_KEY`, `AZURE_OPENAI_API_KEY`/`_ENDPOINT`/`_API_VERSION`, `ACLED_USERNAME`/`ACLED_PASSWORD`, `ACAPS_TOKEN`, `IDMC_API`, `IPC_API_KEY`, `IPC_USER_AGENT`, `CERF_CHOLERA_DATA`, `HS_EMAIL`, `HS_SURVEY_LINK`, `HS_ADMIN_NAME`. `HS_SLACK_URL_TEST` (the `hdx-signals-bot-testing` webhook) is documented in `ENVIRONMENT.md` but is NOT a workflow secret — local/interactive use only"
downstream:
  - "HDX Signals website (data.humdata.org/signals) — public signup + signal archive"
  - "HDX dataset `hdx-signals` on data.humdata.org — published resource, via `hdx-signals-alerts`"
  - "HDX methodology docs (docs.humdata.org/about/hdx-signals) — public trigger/methodology documentation per dataset; migrated off the `un-ocha-centre-for-humanitarian.gitbook.io/hdx-signals` GitBook URL the repo README still links (now 404s)"
  - "Mailchimp `HDX Signals` email subscriber list — external recipients of signal alert emails"
depends_on:
  - "ipc"
  - "jrc-asap"
  - "seas5-skill"
surfaces:
  - {url: "https://ocha-dap.github.io/hdx-signals/", kind: landing, title: "SEAS5 signals review (all locations, by issuance)"}
  - {url: "https://ocha-dap.github.io/hdx-signals/github_page_preview/", title: "Unusual seasonal rainfall forecast", auto: true, first_seen: 2026-12-04}
source_repo: ocha-dap/hdx-signals
source_branch: main
source_sha: f241380
code_ref:
  - "src/indicators/README.md"
  - "src/signals/README.md"
  - "src/utils/cloud_storage.R"
  - "src/utils/push_hdx.R"
  - "src/email/mailchimp"
  - "src/run/run_triage_signals.R"
  - "src/signals/update_homepage_signals.R"
  - "src/images/maps/sf_adm0.R"
  - ".github/workflows/test_signals.yml"
  - "ENVIRONMENT.md"
extra:
  db: "no Postgres/DB tables — all storage is Azure Blob (`hdx-signals` container) plus Mailchimp; not part of the team's `ocha-stratus`/DB conventions"
  indicator_ids: [acled_conflict, acaps_inform_severity, idmc_displacement_conflict, idmc_displacement_disaster, ipc_food_insecurity, jrc_agricultural_hotspots, wfp_market_monitor, who_cholera, seas5_anomaly]
  version: "0.7.0.0 (per `.signals-version` / `CHANGES.md`, 5 December 2026)"
visibility: public
last_synced: "2026-12-06"
---

# HDX Signals

> Runbook. Optimize for "what feeds it, what it emits, and what to do when it breaks at 2am."

## One-liner

*daily (weekdays): scan 9 humanitarian indicator datasets for significant negative changes → generate an AI-summarized alert email + map/plot → stage to Azure → human triages/approves → send via Mailchimp + push the approved dataset to HDX.*

## Jobs & schedule

A pipeline repo is often several jobs/workflows with different schedules. All are GitHub Actions (GHA-only; no Databricks). One indicator = one monitoring job, scheduled at `07:00 UTC` weekdays (SEAS5 monthly, cholera manual), plus supporting jobs for triage, comms, and static-asset maintenance.

| job | ref | schedule | status |
|---|---|---|---|
| Monitor ACLED conflict | `monitor_acled_conflict.yaml` | `0 7 * * 1-5` | live |
| Monitor ACAPS Inform Severity | `monitor_acaps_inform_severity.yaml` | `0 7 * * 1-5` | live |
| Monitor IDMC displacement (conflict) | `monitor_idmc_displacement_conflict.yaml` | `0 7 * * 1-5` | live |
| Monitor IDMC displacement (disaster) | `monitor_idmc_displacement_disaster.yaml` | `0 7 * * 1-5` | live |
| Monitor IPC food insecurity | `monitor_ipc_food_insecurity.yaml` | `0 7 * * 1-5` | live |
| Monitor JRC agricultural hotspots | `monitor_jrc_agricultural_hotspots.yaml` | `0 7 * * 1-5` | live |
| Monitor WFP market monitor | `monitor_wfp_market_monitor.yaml` | `0 7 * * 1-5` | live |
| Monitor SEAS5 anomaly | `monitor_seas5_anomaly.yaml` | `0 7 6-10 * *` (days 6–10 monthly; already-issued signals skipped) | live |
| Monitor WHO cholera | `monitor_who_cholera.yaml` | workflow_dispatch only (**no cron**) | live |
| Triage Signals | `triage_signals.yaml` | workflow_dispatch only (`push` trigger removed 0.6.2.2) | live |
| Publish pages | `publish_pages.yaml` | after a successful Triage Signals run (`workflow_run`) + dispatch | live |
| Post Slack update | `post_slack_update.yaml` | `0 8 * * 1-5` | live |
| Backup Mailchimp audience | `backup_mailchimp.yaml` | `0 8 * * 1` (Mon) | live |
| Run user-analytics | `user_audience_analysis.yml` | `0 8 * * 1` (Mon) | live |
| Check CHANGES.md | `check_changes.yml` | PR to `main` | live |
| Test HDX Signals | `test_signals.yml` | PR to `main` + dispatch | live |
| Lint | `lint.yaml` | push/PR to `main` | live |
| Update indicator mapping / data dictionary / ACLED info / locations data | `update_*.yml` | workflow_dispatch only | live |

Every monitoring job accepts `HS_FIRST_RUN`/`HS_DRY_RUN`/`HS_LOCAL`/`LOG_LEVEL` dispatch inputs so a run can be forced into dry-run/local mode manually; on schedule they default to a live run (`HS_LOCAL=FALSE`, `HS_DRY_RUN=FALSE`).

## Inputs

Nine indicators, each with its own upstream data source (see `dependencies` and `code_ref: src/indicators/*/utils/raw_*.R` for exact pulls):

- **`acled_conflict`** — ACLED API (`acleddata.com`), OAuth-token auth.
- **`acaps_inform_severity`** — ACAPS INFORM Severity Index API.
- **`idmc_displacement_conflict` / `idmc_displacement_disaster`** — IDMC's Internal Displacement Update (IDU) via the `{idmc}` R package; one shared indicator module (`src/indicators/idmc_displacement/`) with `conflict/` and `disaster/` sub-entrypoints.
- **`ipc_food_insecurity`** — IPC/CH API via the `{ripc}` R package (see [`infrastructure/datasets/ipc`](../infrastructure/datasets/ipc.md) for the shared API reference).
- **`jrc_agricultural_hotspots`** — JRC's agricultural production hotspots timeseries (zipped download).
- **`wfp_market_monitor`** — not pulled from a public API; WFP writes `BasketCostChange.csv` directly into a dedicated `wfp` blob container (on the **dev** storage account, read with `DSCI_AZ_BLOB_DEV_SAS_WRITE`) that this repo reads from. `raw()` hard-fails if WFP drops any of `MMFPSNTotImpactMonthlyChange` / `MMFPSNTotImpactMonthlyCode` / `MMFPSNDate` / `CountryName`.
- **`seas5_anomaly`** — ECMWF SEAS5 seasonal rainfall forecasts, *processed upstream* by [`ds-seas5-skill`](../apps/seas5-skill.md): reads `signal_inputs_adm1_latest.parquet` (full-history `signal_inputs_adm1.parquet` when `HS_FIRST_RUN=TRUE`) from the shared `projects` blob container (dev account). One indicator for dry + wet; a country alerts when ≥50% of in-season admin 1 areas have RP ≥5 yr with moderate skill, at most once per issuance month, only issuances from Jan 2026. Its workflow also needs Python 3.11 + Azure OpenAI.
- **`who_cholera`** — not from WHO directly; CERF scrapes WHO AFRO outbreak bulletins and exposes a CSV via a link stored in `CERF_CHOLERA_DATA`.

All indicators also read static reference assets (admin boundaries, location metadata, indicator mapping, data dictionary) from the `hdx-signals` Azure container's `input/` prefix, produced by the `src-static` update scripts (own on-demand workflows).

## Steps

Each indicator's `__init__.R` re-exports a common function surface (`raw()`, `wrangle()`, `alert()`, `plot()`, `map()`, `summary()`) and calls `generate_signals()` (`src/signals`) when run directly, so all 9 monitoring jobs share one orchestration path:

1. Download + wrangle the indicator's raw data (`raw()`/`wrangle()`).
2. Detect new alerts against the indicator's threshold/change logic (`alert()`).
3. On a new alert: build maps/plots (`src/images`), generate an AI-written summary (Azure OpenAI, `gpt-5` deployment, prompts in `src/indicators/{id}/prompts/*.txt`), assemble the HTML email (`src/email/components`), and create (but not send) a Mailchimp template + draft campaign.
4. Stage everything — content, Mailchimp IDs, campaign URLs — to `output/{indicator_id}/signals.parquet` (or `.../test/...` under `HS_DRY_RUN`).
5. **Triage Signals** (`src/run/run_triage_signals.R`, human-driven via `workflow_dispatch` with `USER_COMMAND=APPROVE|DELETE|ARCHIVE` + an explicit confirmation input): on approve, moves the row from the per-indicator staging file into the final `output/signals.parquet`, sends the Mailchimp campaign, calls `update_homepage_signals()` (below), and calls `push_hdx()` to fire a `repository_dispatch` webhook at `OCHA-DAP/hdx-signals-alerts`, which pulls the updated dataset from Azure and publishes it to HDX. On delete, all associated Mailchimp assets (template/campaign/images) are removed programmatically before the staged row is dropped.
6. **`update_homepage_signals()`** (`src/signals/update_homepage_signals.R`, added 0.6.1.0): on an approved triage, writes **one** signal as the first row after the header of `output/hdx_signals_latest3.csv` and drops the oldest, keeping a rolling `n_signals = 3` — when a campaign covers several locations the one signal is picked by preferring HRP locations, then `High concern` alerts, then at random among what's left. It no-ops under `HS_LOCAL=TRUE`, matching `update_az_file()`. Unlike every other output this is a **repo file, not an Azure blob**, so the `Triage Signals` GHA job opens a PR (branch `homepage-signals/<run_id>`, base = the triaged branch) with the change, since `main` requires a PR the Actions token can't bypass; a local/interactive triage just leaves the file modified in the working tree for you to commit yourself. The PR must be merged for the HDX homepage's latest-3 widget to update.
7. **Publish pages** (`src/pages/build_pages.R`, new 0.7.0.0): after every successful triage, rebuilds and deploys a GitHub Pages site with `seas5_anomaly` signals for *all* locations (the SEAS5 email only covers locations with an HRP and links to this page). Needs Pages enabled with GitHub Actions as source.
8. Supporting jobs independently post daily Slack digests of what ran/what alerted (`post_slack_update.yaml`), back up the Mailchimp audience weekly, and compute subscriber/campaign analytics weekly.

Code detail: [`src/indicators/README.md`](https://github.com/OCHA-DAP/hdx-signals/blob/main/src/indicators/README.md), [`src/signals/README.md`](https://github.com/OCHA-DAP/hdx-signals/blob/main/src/signals/README.md).

## Triage from the console

The `workflow_dispatch` triage (step 5) has an interactive equivalent run from the RStudio console — same `triage_signals` module, with a prompt instead of workflow inputs. Signal generation posts a Slack notification; after manual checking, **final sign-off comes from the team lead** before anything is approved and sent.

```r
Sys.setenv(HS_LOCAL = FALSE)
Sys.setenv(HS_DRY_RUN = FALSE)  # FALSE = emails really go to ALL recipients!

box::use(src/signals/triage_signals)
box::use(cs = src/utils/cloud_storage)

cs$read_az_file("input/indicator_mapping.parquet")  # lists the valid indicator_ids

triage_signals$triage_signals(indicator_id, 0, test = FALSE)
```

The second argument is how many staged signals to open in the browser for review (`0` = none). The call then prompts for a user command: **approve** (send), **delete** (drop without sending), **archive** (keep without sending), or do nothing.

Digested from the retired DSCI Confluence space (archive: `confluence/` in `ds-knowledge-base-internal`).

## Outputs

- `output/{indicator_id}/signals.parquet` (+ `/test/` dry-run copy) per indicator — staged, pre-triage alert content, in the Azure `hdx-signals` container.
- `output/signals.parquet` — the approved, published Signals dataset; this is what `hdx-signals-alerts` reads and pushes to the **HDX `hdx-signals` dataset**.
- GitHub Pages site (`_site`) with all-location SEAS5 signals, deployed by `publish_pages`.
- `output/hdx_signals_latest3.csv` — repo-committed (not blob) rolling latest-3-signals file for the HDX homepage widget, maintained by `update_homepage_signals()` and landed via a PR opened by the `Triage Signals` job (see Steps).
- Mailchimp campaigns/templates/images in the `HDX Signals` audience (drafted on alert, sent on triage approval).
- Slack messages to the `hdx-signals-bot` channel (run status + new-signal notices) and `hdx-signals-bot-testing` for test runs.
- Static/reference outputs from the on-demand `update_*` workflows: `indicator_mapping.parquet`, data dictionary, `acled_info.parquet`, locations/adm0/centroids/cities spatial files, HRP list.

## Dependencies

- **Language/tooling**: R with `{box}` for module imports and `{renv}` for package locking — this repo does not use the team's Python `ocha-stratus`/`ocha-lens`/`ocha-relay` stack at all.
- **Storage**: its own Azure Blob helpers (`src/utils/cloud_storage.R`, `{AzureStor}`) against the `hdx-signals` container (prod/dev) plus a separate `wfp` container (dev stage) for externally-supplied WFP data.
- **Email**: its own Mailchimp REST client built on `{httr2}` (`src/email/mailchimp/`) — **not** Listmonk/`ocha-relay` (the team's newer comms convention) and **not** the Python `ocha-mailchimp` library ([`infrastructure/libs/ocha-mailchimp`](../infrastructure/libs/ocha-mailchimp.md)); this predates both.
- **AI summaries**: Azure OpenAI only — the `AzureOpenAI` client (deployment `gpt-5`) in `src/python_scripts/azure_script.py`, sourced into R via `{reticulate}` (`src/utils/python_setup.R`). `OPENAI_API_KEY` is still declared as a workflow secret but the summary code reads only the `AZURE_OPENAI_*` vars.
- **Indicator-specific R packages**: `{ripc}` (IPC), `{idmc}` (IDMC IDU).
- **CI plumbing**: `ocha-dap/hdx-signals-actions@v3`, a shared composite Action that sets up the R/renv environment for every workflow in this repo.
- **Downstream trigger**: `OCHA-DAP/hdx-signals-alerts` repo, invoked via a `repository_dispatch` webhook (`HS_HDX_BEARER`) — the actual Azure→HDX transfer happens there, not in this repo.
- Secret/env inventory: [`ENVIRONMENT.md`](https://github.com/OCHA-DAP/hdx-signals/blob/main/ENVIRONMENT.md) in the repo — **incomplete and partly stale**, see Failure modes; the workflow YAML is authoritative.

## Failure modes & debugging

- **Still not in `infrastructure/pipeline-registry.md`** (checked 2026-12-06: no hdx-signals rows; only the upstream SEAS5 Databricks jobs appear). Health/visibility tracking for its GHA jobs isn't wired into the generated registry sweep yet. `infrastructure/spoke-repos.md` does list the repo (public, no DB row). <!-- TODO: add hdx-signals' GHA jobs to the pipeline registry sweep -->
- **Homepage signals PR can go unmerged.** The `Triage Signals` job only *opens* the `homepage-signals/<run_id>` PR (`workflow_dispatch` is now the only trigger); if nobody merges it, `output/hdx_signals_latest3.csv` on `main` goes stale and the HDX homepage keeps showing an older latest-3 even though triage otherwise succeeded and HDX/Mailchimp are current. Check for an open `homepage-signals/*` PR first if the homepage looks stale.
- **[stale] `ENVIRONMENT.md` is behind the workflows — don't trust it as the inventory.** `ACLED_USERNAME`/`ACLED_PASSWORD` is what `monitor_acled_conflict.yaml` and `src/indicators/acled_conflict/utils/raw_conflict.R` actually use, but `ENVIRONMENT.md` (and that file's own roxygen block) still document `ACLED_EMAIL_ADDRESS`/`ACLED_ACCESS_KEY`. `ENVIRONMENT.md` also omits `ACAPS_TOKEN`, `IPC_USER_AGENT`, `AZURE_OPENAI_API_KEY`/`_ENDPOINT`/`_API_VERSION` and `GITHUB_TOKEN` entirely, and its OpenAI section still describes plain OpenAI rather than Azure OpenAI. Rotate credentials against the workflow YAML, not the doc. <!-- TODO: upstream PR to refresh hdx-signals ENVIRONMENT.md -->
- **[conflict] `src/signals` (and, new in 0.7.0.0, `src/indicators/seas5_anomaly` and `src/pages`) tests are not running in CI at `f241380`** — re-verified: the matrix is still only `src/email/components`, `src/email/mailchimp`, `src/images/maps`, `src/utils`, though `src/signals/__tests__` (incl. `test-filter_alerts.R`), `src/indicators/seas5_anomaly/__tests__` and `src/pages/__tests__` exist. History: 0.6.1.1 (`c2fcd6e`, PR #353) added `src/signals/__init__.R` to the `test_signals.yml` matrix so the `update_homepage_signals()` tests would run on PRs; 0.6.2.0 (`697a925`, PR #351) was branched before that landed and **replaced** that matrix entry with `src/images/maps/__init__.R` instead of adding alongside it. On `main` the matrix is `src/email/components`, `src/email/mailchimp`, `src/images/maps`, `src/utils` — `src/signals/__tests__/test-update_homepage_signals.R` exists but never executes. Silent: CI is green either way. <!-- TODO: upstream one-line PR restoring src/signals/__init__.R (+ seas5_anomaly, pages) to the test_signals.yml matrix -->
- **[stale] The repo README's methodology link is dead.** `README.md` points at `un-ocha-centre-for-humanitarian.gitbook.io/hdx-signals`, which now redirects to `docs.humdata.org/hdx-signals` and 404s. The live docs are at <https://docs.humdata.org/about/hdx-signals> (per-dataset pages under `/datasets`, prompts under `/prompts`).
- **IDMC map generation could error out on far-flung territories** (fixed 0.6.2.0, 11 Sep 2026): a real displacement point inside a location's remote territory that's deliberately trimmed off its display basemap (e.g. Hawaii/Guam for the USA, Easter Island for Chile) used to be treated as bad data and crash map generation, deleting all campaign content for that run. `src/images/maps/sf_adm0.R` now falls back to the location's full, untrimmed boundary before rejecting a point — if a map job still fails on a boundary check, suspect a similarly-trimmed territory not yet covered by the fallback.
- **`who_cholera` is the odd one out in three places** — it's `workflow_dispatch`-only (no `schedule:` block), unlike the 7 weekday indicators which all run `0 7 * * 1-5` (`seas5_anomaly` is monthly, see below); its methodology is in-repo rather than on the public docs site; and it's absent from `metadata/signals_indicators.csv` in `OCHA-DAP/hdx-signals-alerts` (which lists only those 7 — `seas5_anomaly` is not there either as of 2026-12-06), so it isn't in the HDX Signals Map filters. If cholera alerts look stale, the missing cron is why — someone must trigger it manually, or the cron needs adding.
- **Keep `showtext` at 0.9-8 or later — older versions crash on Ubuntu 26.04.** `showtext` 0.9-7 cannot render glyph bitmaps with FreeType 2.14.2 (Ubuntu 26.04): drawing any plot or map text to PNG logs `freetype: error code 98` and then segfaults R in `grid.Call.graphics(C_text, ...)` inside `generate_images()`. The crash comes after alerts are computed and before the signal is saved, so nothing is stored and the same alert crashes again on every run. When `ubuntu-latest` moved to 26.04 on 20 Oct 2026 this stopped all signals until 30 Nov, with every crashed run shown as green (see Retries below). Stopgap: monitors pinned to `ubuntu-24.04` (0.6.3.1, 30 Nov). Fix: `showtext` 0.9-8 in `renv.lock` and monitors back on `ubuntu-latest` (0.6.3.3, `hdx-signals#378`, merged 1 Dec 2026; the first monitor run on Ubuntu 26.04 after the merge, ACAPS, generated 3 signals with no font error). If text rendering breaks again after a runner image change, compare the system FreeType version with what the pinned `showtext` supports before anything else. Incident write-up (internal): `ds-knowledge-base-internal/incidents/2026-10-hdx-signals-silent-crash.md`.
- **A green monitor run does not mean it worked.** Nothing checks the pipeline's output. To confirm a run, look in its log for `Monitoring completed. N signals generated for <indicator>` or `No signals created for <indicator>`; a run with neither line died part-way. If no indicator has produced a signal for a couple of weeks, read the logs rather than trusting the run status. <!-- TODO: add an output-freshness check (no signal from any indicator for N days) -->
- **SEAS5 is monthly and upstream-gated.** The monitor runs days 6–10 each month; if `ds-seas5-skill` has not refreshed `signal_inputs_adm1_latest.parquet` by then, nothing new alerts (re-run by dispatch later; issued signals are skipped). SEAS5 emails go only to HRP locations; no email is created if none of the alerting locations has a plan.
- **Retries**: every monitoring job wraps its `Rscript` call in `nick-fields/retry@v3` (2 attempts, 120s wait, `retry_on: error`) — a single flaky API call won't fail the run outright, but 2 consecutive failures will. The `Rscript` command in each of these steps (9 monitors + `triage_signals`) ends with `|| exit 1` (since 0.6.3.2, 30 Nov 2026) — **keep it**: the action only counts a positive exit code as a failure, so an R process killed by a signal (segfault, out-of-memory kill) would otherwise be reported as success with no retry. Per-attempt timeout is **20 min** for every monitor except `acaps_inform_severity`, which is **50 min** (no comment in the workflow says why; `summary_inform.R` does make extra ACAPS API calls per signal); `triage_signals` uses 5 min.
- **`HS_FIRST_RUN` misuse**: `generate_signals()` throws if a first run is attempted when historical data already exists, or if monitoring is attempted before a first run has ever been done for an indicator — check `HS_FIRST_RUN` wasn't left `TRUE` on a scheduled run.
- **Triage is destructive and manual**: `USER_COMMAND=DELETE` removes Mailchimp templates/campaigns/images by ID before dropping the staged parquet row — always use the repo's triage script rather than manually deleting Mailchimp assets, or the staged parquet and Mailchimp state can desync.
- **CERF cholera feed is an external dependency two hops removed from WHO** — `CERF_CHOLERA_DATA` points at a CERF-hosted scrape of WHO AFRO bulletins, not an official WHO API; if it goes stale or the link rotates, cholera monitoring silently has nothing new to alert on (no schedule to notice either, per above).
- **WFP market monitor data is push-based, not pulled** — WFP writes `BasketCostChange.csv` into the `wfp` dev blob container externally; if WFP stops publishing, the monitor job runs successfully but simply finds no new data (not a code failure). If WFP *changes the schema*, it's the opposite: `raw_market_monitor.R` stops with "Not all required columns available in the raw WFP data" — a loud failure that needs a WFP follow-up, not a code fix.
- **`HS_LOCAL=TRUE`** suppresses all Azure/Mailchimp/OpenAI writes — useful to confirm this is set correctly when a manual dispatch run "succeeded" but nothing shows up staged.
- **Logs**: GitHub Actions run logs per workflow in `OCHA-DAP/hdx-signals`; `LOG_LEVEL` dispatch input controls verbosity (`DEBUG`/`INFO`/`WARNING`/`ERROR`). Slack (`hdx-signals-bot`) carries a daily digest but is not a substitute for checking the Action run itself on failure.
- **Lint is a hard gate**: `lintr::lint_dir()` runs with `LINTR_ERROR_ON_LINT: true` on every push/PR to `main` — a lint violation fails CI outright.

## Developing & testing

R/`{box}` conventions that trip up contributors:

- **Test layout**: each module has an `__init__.R` in its root dir (MRD) and, if it has tests, a `__tests__/` subdir (MTD) with its own `__init__.R`, a `helper-module.R`, and the actual `test-*` files. No `__tests__/` → no tests yet for that module. Run **all** of a module's tests by sourcing the MRD `__init__.R`. Seven modules have tests (`src/email/components`, `src/email/mailchimp`, `src/images/maps`, `src/indicators/seas5_anomaly`, `src/pages`, `src/signals`, `src/utils`) but `test_signals.yml`'s matrix is an explicit hand-maintained list — adding a `__tests__/` dir does **not** wire it into CI, and `src/signals`, `src/indicators/seas5_anomaly` and `src/pages` are currently missing from it (see Failure modes).
- **Interactive stepping**: run the MTD `__init__.R` (skipping its `box::export()` call), then `MTD/helper-module.R`, then open any `test-*` file and run it line by line. The RStudio "Run Tests" button does not work here (known open issue).
- **Internal functions**: tests reach non-exported functions via `impl = attr(mymod, "namespace")` — the pattern from the `{box}` testing vignette.
- **Env vars**: default env-var settings differ between local and GHA runs, so tests use `{withr}` to pin them — the same values apply in both environments.
- **`box::use()` gotcha**: in this repo you cannot mix packages and custom modules in one `box::use()` call (fine in other repos, errors here) — split them into separate calls: `box::use(dplyr, purrr)` then `box::use(./src/random_module)`. `{box.linters}` is a dependency for box-specific lint rules; running `lintr::lint_dir()` locally also needs `{treesitter}` + `{treesitter.r}`, which are **not** in `renv.lock`. (Lint is a hard CI gate — see Failure modes.)
- **Mocking**: tests currently use `{mockery}`, which is superseded per r-lib — the migration target is `testthat::local_mocked_bindings()`. (Stub = canned response, doesn't record calls; mock = also verifies how/how often it was called.)
- **Versioning gate**: a significant PR must bump BOTH `CHANGES.md` and `.signals-version` to the same version, higher than the version on `main`, or the "Check CHANGES.md" CI job fails (`src/repo/check_changes.R` reads `main`'s `.signals-version`/`CHANGES.md` over raw.githubusercontent). Exception, straight from the check's condition: an equal-to-`main` version passes if `main`'s version is dated **today** — i.e. a same-day follow-up branch building on a version just landed needs no further bump.

## Adding a new indicator

Development first: implement the standard function surface for the new indicator module — data fetching (`raw()`), wrangling (`wrangle()`), alert definition (`alert()`), plot/table generation, and summary generation (see Steps).

Then the pre-production checklist (role-based; coordinate via the HDX dev and Data Systems teams):

- Request banner creation (provide the logo), add it to Mailchimp, and update the indicator-info asset on the Azure container with the banner URL.
- Create a folder named with the indicator ID in **both** the prod and dev Azure containers.
- Update the public methodology docs at <https://docs.humdata.org/about/hdx-signals> (source lives in `hdx-signals/docs`).
- Update the Mailchimp subscription form and ask the HDX dev team to deploy it, and to update the subscription page's "Data Coverage" and "Partners" sections.
- Ask the Data Systems team to update the HDX Signals Map filters, after adding the indicator to `metadata/signals_indicators.csv` in `OCHA-DAP/hdx-signals-alerts`.
- Generate and archive historical signals for the new indicator.
- Add a new Mailchimp interest and tag existing subscribers programmatically via `OCHA-DAP/ocha-mailchimp`.
- Update the HDX Signals overview slide deck and replace the exported PDF linked from HDX Signals.

Digested from the retired DSCI Confluence space (archive: `confluence/` in `ds-knowledge-base-internal`).

## Downstream consumers

- **SEAS5 signals GitHub Pages site** (`ocha-dap.github.io/hdx-signals/`) — all-location view linked from the SEAS5 email.
- **HDX Signals** public website and signup (data.humdata.org/signals) — the product this pipeline powers end-to-end.
- **HDX dataset `hdx-signals`** on data.humdata.org — published via the sibling `OCHA-DAP/hdx-signals-alerts` repo.
- **Methodology docs** ([docs.humdata.org/about/hdx-signals](https://docs.humdata.org/about/hdx-signals)) — public per-indicator trigger/methodology documentation, six dataset pages under `/datasets` (agricultural-hotspots, armed-conflict, food-insecurity, inform-severity-index, internal-displacements covering both IDMC indicators, market-monitoring) plus `/prompts`. The `who_cholera` methodology is the exception, documented in-repo (`src/indicators/who_cholera/README.md`) since it isn't publicly subscribable in the same way. These docs moved off GitBook; the repo README's old `gitbook.io` link 404s (see Failure modes).
- **Mailchimp `HDX Signals` subscriber audience** — the actual alert-email recipients.
