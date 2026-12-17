---
content_type: pipeline
name: moz-cholera-monitoring
type: monitoring
status: live
deployment:
  platform: github-actions
  resource_group: null
  jobs:
    - { name: "Cholera Monitoring", ref: ".github/workflows/monitor.yml", schedule: "workflow_dispatch only (Tuesday cron removed 2026-10-12, PR #2); run locally each week", status: live }
inputs:
  - "blob: projects/ds-aa-moz-cholera-monitoring/monitoring/Mozambique Cholera Data*.xlsx (WHO weekly Excel, manually uploaded)"
  - "blob: projects/ds-aa-moz-cholera-monitoring/monitoring/adm2_population_totals.csv (district populations)"
  - "blob: projects/ds-aa-moz-cholera-monitoring/monitoring/district thresholds.xlsx (province 99th-percentile per-100k thresholds)"
  - "blob: projects/ds-aa-moz-cholera-monitoring/monitoring/.last_processed (JSON state file)"
outputs:
  - "Listmonk campaign email to list 102 (alert) or 103 (test)"
  - "blob: projects/ds-aa-moz-cholera-monitoring/monitoring/.last_processed (updated JSON state file)"
dependencies:
  - ocha-stratus
  - "ocha-relay @ git+https://github.com/OCHA-DAP/ocha-relay.git@v0.2.0"
  - openpyxl
  - pandas
  - "Listmonk list 102 (production alerts)"
  - "Listmonk list 103 (test emails)"
  - "GitHub secrets: DSCI_AZ_BLOB_DEV_SAS, DSCI_AZ_BLOB_DEV_SAS_WRITE, DSCI_LISTMONK_BASE_URL, DSCI_LISTMONK_API_USERNAME, DSCI_LISTMONK_API_KEY"
downstream:
  - "frameworks/moz-cholera (2026-05-22, endorsed) — this pipeline IS the operational monitoring for the MOZ cholera AA framework; the trigger logic here implements that framework's district + province pathways"
  - "Mozambique AA response teams / humanitarian partners subscribed to Listmonk list 102"
depends_on: [listmonk]
source_repo: ocha-dap/ds-aa-moz-cholera-monitoring
source_branch: main
source_sha: d4d3af1
code_ref:
  - run_monitoring.py
  - src/blob.py
  - src/thresholds.py
  - src/alert.py
  - src/constants.py
  - src/state.py
  - src/parse.py
  - src/validate.py
  - src/compare.py
  - .github/workflows/monitor.yml
extra:
  blob_stage: dev
  who_upload_note: "WHO Excel arrives by email with rights protection; remove it in Excel, rename to 'Mozambique Cholera Data_<YEAR>_W<NN>.xlsx', upload to the blob folder, then run (see Weekly run)"
  exit_codes: "0=OK/no trigger, 2=trigger activated, 3=no new file (check-new mode), 1=error"
  not_in_deployments_md: true
visibility: internal
last_synced: "2026-06-17"
---

# Mozambique Cholera Monitoring

> Runbook. Optimize for "what feeds it, what it emits, and what to do when it breaks at 2am."

## One-liner

Weekly, run by hand when the WHO file arrives: ingest manually uploaded WHO cholera Excel from blob → validate → parse new weeks → check per-province AA thresholds → email summary campaign via Listmonk.

## Jobs & schedule

There is no schedule. The Tuesday 08:00 UTC cron was removed on 2026-10-12 (PR #2) so that a test email can be checked before the real one goes out. Each week's file is processed by hand as soon as it arrives (see [Weekly run](#weekly-run)).

| job | ref | schedule | status |
|---|---|---|---|
| Cholera Monitoring | `.github/workflows/monitor.yml` | `workflow_dispatch` only | live |

In practice the weekly run is done locally with `run_monitoring.py`; the workflow has had no manual runs since the cron was removed. This pipeline is **not** in the Databricks jobs registry and has no Azure web app.

## Weekly run

This is the full weekly routine, written so that anyone on the team can cover it.

**What a stand-in needs before the first run**

- To be on the WHO email that carries the file. <!-- TODO: name the WHO sender and who to ask to be added to the distribution -->
- A clone of `ocha-dap/ds-aa-moz-cholera-monitoring` with a virtual environment: Python 3.12 (as in the workflow), `pip install -r requirements.txt`.
- The five variables in `.env.example` set in the shell: `DSCI_AZ_BLOB_DEV_SAS`, `DSCI_AZ_BLOB_DEV_SAS_WRITE` (the upload and the state file need write access), `DSCI_LISTMONK_BASE_URL`, `DSCI_LISTMONK_API_USERNAME`, `DSCI_LISTMONK_API_KEY`.
- Claude Code can do steps 3 to 7 when asked. Step 2 has to be done by the person: Claude will not remove a sender's rights protection.

**Steps**

WHO sends the Excel by email each week. The file carries rights protection (IRM / sensitivity label), and the pipeline cannot read a protected file: pandas fails with `Can't find workbook in OLE2 compound document`.

1. **Save the attachment** from the WHO email.
2. **Remove the protection**: open it in Excel, File → Info → Protect Workbook → No Restriction, then save. This needs the recipient's own Microsoft sign-in, so it is done by hand.
3. **Rename** to `Mozambique Cholera Data_<YEAR>_W<NN>.xlsx`, where `<NN>` is the latest populated `Semana` column in the `<YEAR> - Diarrhoea Cases` sheet. Use two digits (`W01` to `W09`): the pipeline takes the last file in alphabetical order, and `W9` sorts after `W10`.
4. **Upload** to the dev blob, container `projects`, folder `ds-aa-moz-cholera-monitoring/monitoring/`. Upload only the renamed file: a file left as `Mozambique Cholera Data Template.xlsx` is never picked as the latest (it sorts before the `_<YEAR>` files) and would overwrite the template already there.
5. **Test run** from the repo, with the `DSCI_*` variables from `.env.example` set:
   ```bash
   python run_monitoring.py --filename "Mozambique Cholera Data_2026_W50.xlsx" --test
   ```
   This sends a `[TEST]` email to Listmonk list 103. Check it.
6. **Real run**, same file, with `--force`:
   ```bash
   python run_monitoring.py --filename "Mozambique Cholera Data_2026_W50.xlsx" --force
   ```
   This sends to list 102. `--force` is needed because the test run already saved `last_week_analyzed`; without it the script prints "No new weeks to process" and sends nothing. `--force` re-checks every populated week of the year, in order, with the saved cooldowns applied, so its status line should match the test run's. A difference means a re-checked earlier week crossed a threshold, and that email has already gone to list 102.
   A run can take up to about 15 minutes: the email map downloads the Mozambique admin boundaries from FieldMaps on every run, and that download has been slow (the W50 real run took 13 minutes). The script prints nothing while it waits.
7. **Confirm delivery** in Listmonk: the campaign (named `moz-cholera-semana-<NN>-<timestamp>`, ID printed by the script) should show `finished` with `sent` equal to `to_send`. The shared Listmonk instance has marked campaigns `finished` with `sent = 0` before; if that happens, run step 6 again (it creates a new campaign).

Passing `--filename` avoids picking up any other file in the folder that starts with `Mozambique Cholera Data` and sorts later (for example a `_W34_outdated.xlsx` copy).

## Inputs

**Primary data (manual step required):**
- WHO weekly Excel report: uploaded manually to `projects/ds-aa-moz-cholera-monitoring/monitoring/` in Azure Blob (dev stage). Filename must start with `Mozambique Cholera Data`. The pipeline detects the lexicographically latest file.

**Reference files (static, in the same blob folder):**
- `adm2_population_totals.csv` — district populations (ADM2_PCODE, ADM1_PT, sum_population) for per-100k calculations.
- `district thresholds.xlsx` — province-level 99th-percentile per-100k case thresholds.

**State file:**
- `.last_processed` (JSON) — tracks `last_file_processed`, `last_week_analyzed`, and `activated_provinces` (province → activation week label). Read at start, written at end of every run.

**Excel format expected:**
Sheet named `{YEAR} - Casos` (e.g. `2026 - Casos`), columns: `província`, `distrito`, `adm2_pcode`, then `Semana 1` through `Semana 53`. The WHO file is cumulative — all weeks from Semana 1 are present in each file.

## Steps

1. **Check for new file** (scheduled runs only): compare latest blob file against `last_file_processed`; skip if unchanged.
2. **Download + validate**: sheet names, required columns (`província`, `distrito`, `adm2_pcode`), pcode format (`MZxxxx`).
3. **Parse**: year-aware sheet selection (picks highest year's `{YEAR} - Casos` sheet). Extracts all populated week columns.
4. **Determine new weeks**: compares populated weeks to `last_week_analyzed`; handles year rollover.
5. **Load reference data**: population CSV + thresholds Excel from blob (failures are non-fatal; falls back to floor-only mode).
6. **Threshold evaluation** (per new week, in chronological order):
   - **District trigger**: per province, >= 2 districts meet all of: (a) cases >= floor (100/week non-capital, 300 capital) in all 3 consecutive weeks; AND (b) in each week, cases >= 4x prior week OR cases/100k >= province 99th percentile threshold.
   - **Province RED trigger**: province total >= 2,500 cases for 3 consecutive weeks.
   - **Maputo City**: all districts summed into a synthetic total; applies capital-floor + 4x/per-100k trigger logic.
   - **6-month cooldown**: provinces that triggered within the past 180 days are skipped (reported in email but not re-triggered).
   - Processes weeks in order; records first crossing per province across the batch.
7. **Week-on-week comparison**: top 10 district increases, counts of increases/decreases.
8. **Email via Listmonk** (`ocha-relay`): creates and immediately sends a campaign to list 102 (production) or 103 (test). Subject: `Mozambique Cholera Monitoring | Week N`.
9. **Save state**: updates `.last_processed` blob with new `last_file_processed`, `last_week_analyzed`, `activated_provinces`.

## Outputs

- **Listmonk email campaign** to list 102 (alert) or 103 (test): HTML email with trigger status badge, per-province triggered district tables (with cases by week, per-100k, and thresholds), cooldown table, and week-on-week comparison.
- **State file** (blob): updated `.last_processed` JSON — persists progress and cooldown state across runs.
- The pipeline writes **no DB tables** and no additional blob files beyond the state.

## Dependencies

| Library / service | Role |
|---|---|
| `ocha-stratus` | Blob read/write (`load_blob_data`, `upload_blob_data`, `list_container_blobs`) using `stage="dev"`, `container_name="projects"` |
| `ocha-relay` v0.2.0 | Listmonk email (`ListmonkClient.from_env()`) |
| `openpyxl` | Excel parsing |
| `pandas` | Data manipulation |
| Listmonk list 102 | Production alert recipients |
| Listmonk list 103 | Test email recipients |

**Secrets required (org-level GitHub secrets):**

| Secret | Purpose |
|---|---|
| `DSCI_AZ_BLOB_DEV_SAS` | Blob read SAS token |
| `DSCI_AZ_BLOB_DEV_SAS_WRITE` | Blob write SAS token (for state file) |
| `DSCI_LISTMONK_BASE_URL` | Listmonk API base URL (include `/api` suffix) |
| `DSCI_LISTMONK_API_USERNAME` | Listmonk API username |
| `DSCI_LISTMONK_API_KEY` | Listmonk API key |

## Failure modes & debugging

**Protected file:** if the rights protection was not removed before upload, the file cannot be opened (`Can't find workbook in OLE2 compound document`). Remove the protection in Excel, save, and upload again under the same name.

**No new weeks:** the script exits 0 with "No new weeks to process" when the file holds no week after `last_week_analyzed`. This is expected for the real run after a test run unless `--force` is passed (see [Weekly run](#weekly-run)). The filename must start with `Mozambique Cholera Data`.

**Validation failure (exit 1):** Check Actions logs for "VALIDATION FAILED" lines. Common causes: wrong sheet name (must match `{YEAR} - Casos`), missing required columns, or malformed pcodes (must be `MZxxxx`).

**Email failure (non-fatal):** If Listmonk is unreachable, the script prints a WARNING and continues. The state is still saved. Check the log for "Failed to send alert email". Verify `DSCI_LISTMONK_*` secrets and Listmonk service health.

**State file corruption:** If `.last_processed` is malformed JSON, `load_state()` falls back to `{}` (empty state) and the pipeline re-processes from the beginning. This is safe but will re-send emails for already-processed weeks unless `--no-email` is used. Use `--force` + `--no-email` to re-process without emailing, then inspect state.

**Cooldown prevents expected trigger:** The `activated_provinces` dict in `.last_processed` tracks when each province last triggered. If a province that should trigger is in cooldown, use `--ignore-cooldown` to bypass for testing (does not modify state), or `--reset-cooldown` to clear all cooldown dates.

**Re-processing a specific file:** Use `workflow_dispatch` with the `filename` input, or locally:
```bash
python run_monitoring.py --filename "Mozambique Cholera Data 2026 W22.xlsx" --no-email --verbose
```

**Logs:** GitHub Actions run logs at `Actions → Cholera Monitoring`. Exit codes: 0=OK/no trigger, 2=trigger activated, 1=error, 3=no new file (check-new mode only).

**Note on blob stage:** `STAGE = "dev"` is hardcoded in `src/constants.py`. The pipeline reads/writes from the dev blob even in production GHA runs. This is intentional for this pipeline (no prod/dev separation for blob storage).

## Downstream consumers

This pipeline is the **operational monitoring** for the endorsed **MOZ cholera AA framework** ([`frameworks/moz-cholera` 2026-05-22](../frameworks/moz-cholera/2026-05-22.md), framework repo `ocha-dap/ds-aa-moz-cholera`). The district + province trigger logic here implements that framework's two pathways; a trigger here (exit 2) is the signal that the framework's AA activation criteria have been met (CERF releases on activation).

Alert emails go to humanitarian partners and Mozambique AA response teams subscribed to Listmonk list 102. No downstream **pipeline or app** reads this pipeline's machine outputs — the email + state file are the terminal outputs; the human/framework decision is the consumer.

## Discrepancies

- `[gap]` **Not in the deployments registry.** This GitHub Actions pipeline is not listed in `infrastructure/deployments.md` (GHA table only covers floodexposure-monitoring, nhc-forecast, imerg, hurricanes-monitoring). The deployment here is verified directly against `.github/workflows/monitor.yml` (single `monitor` job, `workflow_dispatch` only since 2026-10-12). The registry should grow to include it. Flagged via `extra.not_in_deployments_md`.
- `[stale]` **Dev blob in production.** `STAGE = "dev"` is hardcoded in `src/constants.py`; the pipeline reads/writes the **dev** blob (`projects` container) even on production runs. Intentional for this repo (no prod/dev blob split), but it means prod state and reference files live under the dev SAS — note when auditing dev-stage storage. Captured in `extra.blob_stage: dev`.
- `[gap]` **Manual upstream step.** The WHO Excel is **not** ingested automatically — it arrives by email with rights protection, which has to be removed in Excel before the file is renamed and uploaded (see [Weekly run](#weekly-run)). Captured in `extra.who_upload_note`.
