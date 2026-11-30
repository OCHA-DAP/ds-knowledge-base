---
content_type: pipeline
name: cerf-supplement
type: annotation
status: live
deployment:
  platform: databricks
  resource_group: null
  # One Databricks job (databricks.yml, Job Compute policy), five chained tasks running the
  # unchanged scripts via databricks/run_task.py. Replaced four workflow_run-chained GitHub
  # Actions workflows on 2026-09-25 (runners lost DB access). Only deploy-site stays on GHA.
  jobs:
    - { name: "CERF Supplement Daily", ref: "databricks.yml (job id 326008260177607; tasks refresh → match_storms → match_droughts → publish_site → refresh_mirrors → refresh_cbpf_full)", schedule: "daily 13:00 UTC", status: live }
    - { name: "deploy-site", ref: ".github/workflows/deploy-site.yml", schedule: "dispatched by publish_site and refresh_cbpf_full + push + daily 16:00 UTC backstop; reads review/data.json and mirror/meta.json from the dev blob, no DB", status: live }
inputs:
  - "OneGMS API: https://cerfgms-webapi.unocha.org/v1/application/All.xml (all CERF applications, XML) — refreshed into aa.cerf_allocation each run"
  - "CBPF OData API: https://cbpfapi.unocha.org/vo2/odata (AllocationTypes + MstPooledFund + per-fund ProjectSummary) — refreshed into aa.cbpf_* each run (see datasets/cbpf-odata.md)"
  - "CBPF API, EVERYTHING public: vo3 + vo1 OData entity sets, the 33 public GlobalGenericDataExtract stored queries (fetched as CSV — JSON drops columns), the Beneficiary Data Tool — refreshed into schema cbpf daily by task refresh_cbpf_full, the job's last (see datasets/cbpf-odata.md)"
  - "OneGMS API: https://cerfgms-webapi.unocha.org/v1/project/All.json (all agency projects, ~18 MB; the server sometimes drops the connection a few minutes in, so the fetch gets 5 attempts with 5-minute waits) — refreshed into aa.cerf_project (+ _sector/_country) each run"
  - "DB table: storms.ibtracs_storms (sid, name, season — the matchable storm universe)"
  - "DB tables: aa.cerf_allocation_storm + aa.cerf_supplement (existing matches/periods, read each run)"
outputs:
  - "DB table: aa.cerf_allocation (the pure OneGMS mirror — refresh_mirror.py is its sole writer)"
  - "DB tables: aa.cerf_project + aa.cerf_project_sector + aa.cerf_project_country (project-level OneGMS mirror, keyed project_code — refresh_projects.py is their sole writer; matchers don't read them)"
  - "DB tables: aa.cbpf_allocation (737 Standard/Reserve envelopes, key (pooled_fund_id, allocation_type_id) — AllocationTypeId alone collides across funds) + aa.cbpf_fund (46 pooled funds incl. RhPF) — refresh_cbpf.py sole writer; also (re)creates aa.v_allocation, the fund-agnostic UNION view over the CERF + CBPF allocation mirrors"
  - "DB tables: aa.cbpf_project (16.3k; one row per grant to ONE implementing partner, key chf_project_code) + aa.cbpf_project_cluster + aa.cbpf_project_subip (##-delimited sub-IP cells exploded) — refresh_cbpf_projects.py sole writer"
  - "DB schema cbpf (74 tables + 3 views; tables = verbatim API responses, derived cuts are views): the complete raw mirror of the public CBPF API, one table per surface, API column names snake_cased + typed, full-replaced daily, fetched_at on every row, cbpf.mirror_run per load — refresh_cbpf_full.py sole writer; registry src/cbpf_registry.py is the single source of what/how; monthly snapshotting planned on top"
  - "DB tables: aa.cerf_contribution (CERF GMS donorcontribution.json, one row per contribution keyed contribution_code; pledge/commitment/received legs summed — received_usd is the cash-in-year base) + aa.cbpf_contribution (CBPF OData ContributionTotal, fund × donor × fiscal year, paid + pledged; pooled_fund_id resolved by name) + aa.v_contribution (fund-agnostic union, donor names harmonized) — refresh_contributions.py, sole writer; the base for donor shares of AA (ds-aa-tracking dash-donors.html)"
  - "DB table: aa.cerf_allocation_storm (application_code, sid) — one row per matched storm"
  - "DB table: aa.cerf_supplement (application_code, not_tc, not_drought, valid_month/year_start/end, confidence, notes, updated_at)"
  - "GitHub Pages site: landing page https://ocha-dap.github.io/ds-cerf-supplement/ (team landing-page convention) → /review/ Storms + Droughts tabs (site/review/data.json, regenerated each deploy) + /mirror/ CBPF ERD"
  - "GitHub Pages page: https://ocha-dap.github.io/ds-cerf-supplement/mirror/ — ERD of the whole CBPF mirror (schema cbpf + aa.cbpf_*) with live row counts/columns from site/mirror/meta.json (export_cbpf_erd.py, last step of task refresh_cbpf_full; parked on the dev blob for deploy-site)"
  - "GitHub issues (labels cerf-sid, cerf-drought) for allocations needing human input"
dependencies:
  - "ocha-stratus (DB read/write engine)"
  - "DSCI_AZ_DB_DEV_HOST / _UID / _PW (read)"
  - "DSCI_AZ_DB_DEV_UID_WRITE / _PW_WRITE (write — daily writers)"
  - "PGSSLMODE=require (Azure Postgres SSL)"
  - "CLAUDE_CODE_OAUTH_TOKEN (Claude Code, for the match-storms Claude job)"
  - "CERF_SUPPLEMENT_GH_TOKEN (dsci secret, exposed to the tasks as GITHUB_TOKEN: issues read/write + deploy dispatch)"
downstream:
  - "aa schema joins: aa.cerf_allocation_storm × aa.cerf_allocation × storms.ibtracs_storms (allocation × storm × track)"
depends_on:
  - "storms-pipeline"      # storms.ibtracs_storms (Databricks 'Run IBTrACS' job) — a storm must be ingested before it can be matched
  - "cerf-onegms"          # the OneGMS feed dataset; this pipeline now upserts its feed columns into aa.cerf_allocation (refresh_mirror.py), while ds-aa-tracking owns the AA layer (D115)
discrepancies:
  - "[gap] storms.ibtracs_storms is only current to ~Feb 2026 (provisional storms); allocations whose storm isn't ingested yet (e.g. Maila/Sinlaku Apr 2026) stay open until storms-pipeline catches up, then auto-match."
  - "[gap] 22 of 193 RR drought allocations remain unresolved after the two-pass 2026-07-14 backfill (155 dated ≥ 0.8, 16 flagged not_drought ≥ 0.9) — each has an open cerf-drought issue with the sub-threshold suggestion (mixed-driver crises: Zimbabwe 2008-10 economic collapse, Lesotho/Nepal food-price entanglement, bimodal-season ambiguity)."
  - "[resolved 2026-07-13/D83] aa.cerf_allocation is now a PURE OneGMS mirror with refresh_mirror.py as its sole writer — the curated aa_adhoc/aa_note columns moved into aa.activation_allocation (the KB's DB-as-source crosswalk, curated via the kb-aa-links confirm flow; owned by ds-aa-tracking and frozen since 2026-10-05, superseded by aa.activation_funding — D115). See cerf-onegms.md."
surfaces:
  - {url: "https://ocha-dap.github.io/ds-cerf-supplement/", kind: landing, title: "CERF & CBPF allocation data — site landing page (hand-edited cards; products under their own paths since 2026-11-28)"}
  - {url: "https://ocha-dap.github.io/ds-cerf-supplement/review/", kind: dashboard, title: "CERF supplement review — Storms + Droughts tabs (moved from / on 2026-11-28)"}
  - {url: "https://ocha-dap.github.io/ds-cerf-supplement/mirror/", kind: docs, title: "CBPF mirror — entity-relationship diagram"}
source_repo: ocha-dap/ds-cerf-supplement
source_branch: main
source_sha: 30461be
code_ref:
  - "src/cerf_api.py — OneGMS API fetch + XML parse (RR/UF, keyed ApplicationCode; classify_type Storm/Drought)"
  - "src/db.py — storms.ibtracs_storms query"
  - "src/storage.py — DB read/write for aa.cerf_supplement + aa.cerf_allocation_storm"
  - "scripts/refresh_mirror.py — daily OneGMS-feed upsert into aa.cerf_allocation (sole writer of the pure mirror)"
  - "scripts/refresh_projects.py — daily OneGMS project-feed upsert into aa.cerf_project + _sector/_country splits (sole writer; key projectCode — projectID has ~3.1k collisions)"
  - "scripts/refresh_cbpf.py — daily CBPF/RhPF allocation + fund mirror from the CBPF OData API, + aa.v_allocation view (sole writer; CERF rows in that feed excluded)"
  - "scripts/refresh_cbpf_projects.py — daily CBPF project-level mirror (per-fund ProjectSummary fetch; cluster + sub-IP splits; admin locations deliberately not mirrored)"
  - "scripts/refresh_contributions.py — daily donor-contribution mirror: CERF GMS donorcontribution.json (upsert) + CBPF OData ContributionTotal (full replace; ~12 repeated keys summed), + aa.v_contribution view (sole writer)"
  - "src/cbpf_api.py + src/bdt_api.py — clients for the public CBPF OData API (entity sets + stored queries, CSV-first, error-shape detection, per-fund fan-out, mojibake repair) and the Beneficiary Data Tool"
  - "src/cbpf_registry.py + src/cbpf_mirror.py + scripts/refresh_cbpf_full.py — the registry-driven complete raw mirror into schema cbpf (first step of task refresh_cbpf_full); the registry tail lists what was probed and left out"
  - "scripts/export_cbpf_erd.py + site/mirror/index.html — CBPF mirror ERD page (Mermaid; registry + live DB introspection; meta.json made by task refresh_cbpf_full and parked on the dev blob)"
  - "scripts/check_storm_sids.py — daily deterministic backfill + issue management (first step of task match_storms; issue helpers shared via label= param)"
  - "scripts/prepare_claude_input.py + prompts/match_storms.md + scripts/apply_claude_matches.py — Claude storm matcher (task match_storms, after the deterministic step; run headlessly by scripts/run_claude.py)"
  - "scripts/prepare_drought_input.py + prompts/match_droughts.md + scripts/apply_drought_matches.py — Claude drought matcher (task match_droughts)"
  - "scripts/export_site_data.py + site/review/index.html — Storms/Droughts review page; site/index.html + site/assets/ — HDX v2 landing page (hand-edited cards); scripts/publish_site_data.py + scripts/fetch_site_data.py + src/site_blob.py — the site files' round trip through the dev blob"
extra:
  db_schema: aa
  key_column: ApplicationCode
  scope: "Rapid Response storm + drought allocations (WindowFullName='Rapid Response'); Underfunded excluded by definition"
  python_version: "3.12 (psycopg2-binary fails on 3.14+); the Databricks job installs its libraries from PyPI (ocha-stratus>=0.1.7); the deploy-site workflow installs with uv --no-sources"
visibility: internal
last_synced: "2026-11-28"
---

# CERF Supplement

> Runbook. Optimize for "what feeds it, what it emits, and what to do when it breaks at 2am."

## One-liner

Enriches CERF **storm** allocations with the IBTrACS storm(s) they responded to (and
flags the ones that aren't tropical cyclones), and CERF **drought** allocations with
their **valid period** — the months of the actual meteorological drought (rainfall
deficit), often up to a year before the allocation. Fully automated as a **chained
daily pipeline**: refresh the OneGMS mirror → match storms → match droughts → deploy.
The annotations live in the dev DB (`aa` schema) and publish to a static GitHub Pages
site. Since 2026-08 this repo is also **the home of all OneGMS mirrors**: the CERF
allocation + project mirrors and the **CBPF/regional-fund mirrors**
(`aa.cbpf_allocation`/`_fund`/`_project*`, from the public
[CBPF OData API](../infrastructure/datasets/cbpf-odata.md)) plus `aa.v_allocation`,
the fund-agnostic union view — and since 2026-09 the **complete raw mirror of the public
CBPF API** in schema `cbpf` (~70 tables, registry-driven, its own daily workflow, ERD at
<https://ocha-dap.github.io/ds-cerf-supplement/mirror/>). Future OneGMS-sourced mirrors belong here too. Humans are looped in only for uncertain cases, via GitHub issues (Claude-proposed
periods below the 0.8 confidence bar are suggested on the issue, not written).

Keyed on **`ApplicationCode`** — `ApplicationID` is NOT unique in the OneGMS feed
(~431 collisions). Scope is **Rapid Response** storm allocations only (Underfunded
Emergencies aren't triggered by a specific storm, so they're out of scope).

## Jobs & schedule

One Databricks job, **CERF Supplement Daily** (`databricks.yml`, job 326008260177607,
13:00 UTC (05:30 UTC until 2026-11, moved because the 05:30 project feed often lacked sector rows; [#144](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/144)), pulls `main` at run time — code ships on merge, `databricks bundle deploy -t prod
-p DEFAULT` only when the job config changes). Five chained tasks on one ephemeral Job
Compute cluster, each running the unchanged scripts in order through
`databricks/run_task.py` (sets `STAGE`, copies `src/`+`scripts/`+`prompts/` off wsfs,
resolves the two extra `dsci` secrets, stops at the first failure — except in
`refresh_mirrors`, which passes `--keep-going` once the bundle is deployed after
[#138](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/138): each mirror runs even if
an earlier one failed, and the task fails at the end). Since 2026-09-25;
before that the same chain was four `workflow_run`-linked GitHub Actions workflows.

**Dev-target copy (not the production job).** `[dev adm_tdowning] CERF Supplement Daily`
(job `39699163269657`) is a personal `-t dev` deploy of the same bundle. It first appeared
2026-11-28 ([#885](https://github.com/OCHA-DAP/ds-knowledge-base/issues/885)). It runs on
Job Compute (single node) with the schedule **paused**, as
[databricks.md](../infrastructure/databricks.md) requires for dev-target jobs, so it runs
only when someone starts it by hand. The [pipeline registry](../infrastructure/pipeline-registry.md)
lists it writing the same `aa.*` tables as job 326008260177607, plus a `cbpf.*` schema
that the production job doesn't write. The likely source is the unmerged
`cbpf-full-mirror` branch (`refresh_cbpf_full.py`, see `infrastructure/db-erd.yml`), but
that link isn't confirmed. Both jobs write the same **dev** database, so a manual dev run
writes into the tables the production job maintains, whatever code is on the deployed branch. Treat 326008260177607 as the source of
truth for health and schedule.

<!-- TODO: confirm with the job owner what the dev deploy is testing (cbpf-full-mirror?) and
whether it should be removed (`databricks bundle destroy -t dev`) once that work merges. -->


```
refresh ─▶ match_storms ─▶ match_droughts ─▶ publish_site ─┬─▶ (GitHub Actions) deploy-site
                                                          └─▶ refresh_mirrors (run_if ALL_DONE)
```

The matchers need only the allocation mirror, so since 2026-10-14
([ds-cerf-supplement#137](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/137); project-feed retry
[#136](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/136)) the other four
mirrors run last, in `refresh_mirrors` with `run_if: ALL_DONE`: a flaky project or CBPF
feed still fails the job, which sends the failure email, but no longer skips the matchers
or the site. Tasks
run one at a time on purpose — `run_task.py` copies the code into one fixed local dir, so
two tasks running at once on the shared cluster would overwrite each other's files.

| task | what it does |
|---|---|
| `refresh` | `refresh_mirror`: upsert the OneGMS feed into `aa.cerf_allocation` (feed columns + deterministic `aa_keyword`; sole writer of the pure mirror); makes new allocations matchable |
| `match_storms` | **deterministic** (`check_storm_sids --write`): parse storm name(s) from the title → resolve against `storms.ibtracs_storms`; auto-backfill unambiguous matches; open a `cerf-sid` issue for the rest; auto-close resolved/out-of-scope. **Claude** (`prepare_claude_input` → `run_claude prompts/match_storms.md` → `apply_claude_matches`): Claude Code researches the still-unresolved ones (summary + web), reads human replies on open issues (authoritative), applies only confidence ≥ 0.8 validated matches |
| `match_droughts` | no deterministic stage: Claude Code dates each undated RR drought allocation's valid (rainfall-deficit) period from the OneGMS narratives + the cerf.un.org project titles + web (climatological rainy-season fallback when no source names the season); apply validates (months 1–12, span ≤ 24 mo, within 2 yrs of the allocation) and writes only confidence ≥ 0.8 (confidence + reasoning stored on the row), or `not_drought` at ≥ 0.9; the rest get a `cerf-drought` issue with the suggestion. Prepare skips undated allocations whose issue is open with no reply — daily workload = new allocations + replies, not the backlog |
| `publish_site` | `export_site_data` rebuilds `site/data.json` from the DB; `publish_site_data` uploads it to the dev blob (`projects/ds-cerf-supplement/site/data.json`) and dispatches `deploy-site.yml`, which downloads it (`fetch_site_data.py`) and deploys `site/` to GitHub Pages |
| `refresh_mirrors` | `run_if: ALL_DONE`. `refresh_cbpf` → `refresh_cbpf_projects` → `refresh_contributions` → `refresh_projects`: the CBPF, donor-contribution and CERF project mirrors, which nothing above reads. The project feed goes last because it is the flakiest. `--keep-going` (from the bundle deploy after #138): one mirror failing doesn't stop the others. Any CBPF pooled fund id with stored rows but no project in the run's data (failed fetch, empty answer, fund missing from `MstPooledFund`, or AP501 answering for only some envelopes) keeps its previous rows in `aa.cbpf_project*` (every other fund is refreshed) and the script exits non-zero naming it ([#138](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/138), [#139](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/139); before that the fund was silently dropped on a green run). Not caught: a partial answer under the same id. The CERF project mirror does the same per project: a project with stored sector or country rows but none in the feed keeps them and the script exits non-zero ([#140](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/140)). Before loading, a feed like that is downloaded again (one 10-min attempt after each 10-min wait, for up to an hour, a cost cap) and the download missing the fewest rows is loaded ([#143](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/143)) |

**The Claude steps run the Claude Code CLI headlessly on the cluster** (`scripts/run_claude.py`:
installs the CLI with the native installer at run time, `--allowedTools Read,Write,Edit,WebSearch,WebFetch`,
model `claude-sonnet-5`, every `DSCI_*` variable stripped from Claude's environment — as
on GitHub, Claude never holds DB credentials; the apply scripts do all validated writes).
Two `dsci` secrets beyond the policy-injected `DSCI_AZ_*`, resolved by the wrapper with
`--secret` (a missing key fails the task with a readable message rather than the cluster
launch): `CERF_SUPPLEMENT_GH_TOKEN` (exposed as `GITHUB_TOKEN`; a `repo`+`workflow`-scoped
PAT — issues + deploy dispatch) and `CLAUDE_CODE_OAUTH_TOKEN`. Automation comments are
recognised by their `🤖`/`✅` prefixes, so a user-owned token does not turn the job's own
comments into "human guidance".

**Matchers chain rather than fan out** — both write `aa.cerf_supplement` via a
transactional full-replace, so they must not run concurrently. Add another matcher as
a new task `depends_on` the last one, and move `publish_site`'s dependency to it.

## Inputs

1. **OneGMS CERF API** (`.../application/All.xml`) — all CERF applications; `refresh_mirror.py` upserts the whole feed into `aa.cerf_allocation`, and `src/cerf_api.py` parses it for matching (filtered to `EmergencyTypeName=="Storm"` & `WindowFullName=="Rapid Response"`).
2. **`storms.ibtracs_storms`** (`sid`, `name`, `season`) — the matchable storm universe; a storm must be ingested here before it can be matched.
3. **`aa.cerf_supplement` + `aa.cerf_allocation_storm`** — the existing matches, read at the start of each run.

## Outputs (source of truth = the DB, schema `aa`)

- **`aa.cerf_allocation`** — the **pure OneGMS mirror**, refreshed daily by `refresh_mirror.py` (idempotent upsert keyed on `application_code`; sole writer). The AA layer (activations and the curated activation↔allocation links, `aa.activation_funding`) lives in separate tables owned by [ds-aa-tracking](aa-tracking.md) (D115); the KB-era `aa.actual_activation` + `aa.activation_allocation` are frozen there.
- **`aa.cerf_allocation_storm (application_code, sid, updated_at)`** — one row per matched storm (multi-storm friendly, e.g. Haiti 2008 = Fay/Gustav/Hanna/Ike). Joins to `aa.cerf_allocation` on `application_code` and `storms.ibtracs_storms` on `sid`.
- **`aa.cerf_supplement (application_code, not_tc, not_drought, valid_month_start, valid_year_start, valid_month_end, valid_year_end, confidence, notes, updated_at)`** — per-allocation annotations. `not_tc=true` marks a storm allocation that is definitely not a tropical cyclone (tornado, winter storm, inland flooding outside any TC basin) — it will never be in IBTrACS. `not_drought=true` is its drought analogue: a "Drought"-typed allocation with no meteorological drought behind it (the 2008 food-price-crisis allocations, conflict/displacement responses) — auto-applied only at confidence ≥ 0.9 (vs 0.8 for periods), and a real period supersedes it. `valid_*` capture the drought valid period (start/end month+year — the rainfall-deficit months, which can span a year boundary and usually precede the allocation; for anticipatory allocations it's the forecast failed season). `confidence` is the Claude matcher's stated confidence for auto-applied picks (NULL = human-set); `notes` carries the reasoning (which season(s) failed, or the real driver).
- **GitHub Pages site** `https://ocha-dap.github.io/ds-cerf-supplement/` — a landing page; the review page at `/review/` has the Storms tab (matched / not-a-TC / needs-storm) + Droughts tab (dated with confidence % / needs-period), and `/mirror/` is the CBPF mirror ERD. `site/review/data.json` and `site/mirror/meta.json` are regenerated by the Databricks job and parked on the dev blob, not committed.
- **Schema `cbpf`** (dev DB) — the complete raw mirror of the public CBPF API (74 tables + 3 views), full-replaced daily by the job's last task, `refresh_cbpf_full`; see [datasets/cbpf-odata.md](../infrastructure/datasets/cbpf-odata.md).
- **GitHub issues** (labels `cerf-sid`, `cerf-drought`) — one per allocation needing human input; `review`-labelled issues double-check existing matches.

```sql
-- allocation × storm × track
SELECT a.country_name, a.year, i.name, i.season
FROM aa.cerf_allocation_storm s
JOIN aa.cerf_allocation   a USING (application_code)
JOIN storms.ibtracs_storms i USING (sid);
```

Upstream OneGMS feed: [`cerf-onegms`](../infrastructure/datasets/cerf-onegms.md) (`aa.cerf_allocation`). Live table snapshots: `infrastructure/db-schema-dev.md`.

## Human-in-the-loop (issues)

- Anything the automation can't resolve gets an issue (assigned + @-mentioning the maintainer): `cerf-sid` with candidate IBTrACS storms and research links; `cerf-drought` with the allocation narrative excerpt and Claude's sub-threshold suggestion + reasoning.
- **Reply on the issue** in plain language — "it's Beryl", "not a TC", "suggestion is correct", "Oct 2020 – Mar 2021", "not a drought". The next matcher run treats your comment as authoritative, applies it, and closes the issue.
- `review`-labelled issues (`scripts/raise_review_issues.py`) flag existing matches for a double-check; the checker never auto-closes them — they wait for your reply.

## Storage & code internals

`src/storage.py` reads/writes the two `aa` tables but keeps the legacy DataFrame API
(`load_supplemental`/`save_supplemental`/`upsert_annotation`/`remove_annotation`;
`sids` column is a JSON list string) so all callers are unchanged. `save_supplemental`
does a transactional full-replace of both tables (small, single-writer). Writers use
`get_engine(write=True)`; readers the read engine. History: the store was a blob
parquet (`global/dev/cerf/cerf_supplemental_data.parquet`) until 2026-07 — migrated to
the DB by `scripts/migrate_blob_to_db.py`; the blob is retired.

## Failure modes & debugging

| Symptom | Likely cause | Check |
|---|---|---|
| `refresh` or `refresh_mirrors` red: `feed fetch attempt N/N failed … RemoteDisconnected` or an HTTP 500 | OneGMS or CBPF API outage (transient: 2026-10-05 CBPF `ContributionTotal` 500; 2026-10-13 project feed dropped all 3 attempts) | `curl` the failing endpoint; once it answers, repair the same run: `databricks jobs repair-run --json '{"run_id": <id>, "rerun_tasks": ["<failed task>"], "rerun_dependent_tasks": true}' --no-wait` (refresh scripts are idempotent) |
| `refresh_mirrors` red: `ERROR: CBPF project mirror incomplete — …` | the CBPF OData API failed or answered without some fund's projects (`fetch failed for <abbrv>` and/or `kept the previous rows of … <name> (id N, n projects)`); those rows were kept, every other fund refreshed, the other mirrors still ran (with `--keep-going`) | `curl 'https://cbpfapi.unocha.org/vo2/odata/ProjectSummary?poolfundAbbrv=<abbrv>&$format=json'`; once it answers, repair with `rerun_tasks: ["refresh_mirrors"]` (nothing depends on it). If the fund really left the API (red every day, same id), drop its rows once: `python scripts/refresh_cbpf_projects.py --forget-fund <id>` (needs dev write creds: DB tunnel locally, or a one-off Databricks run) |
| `refresh_mirrors` red: `ERROR: CERF project mirror incomplete — N project(s) in the feed came back with no cerf_project_sector rows …` | the OneGMS project feed answered with an empty `projectsectors` list for many newer `CERF-…` projects, with everything else complete (666 on 2026-10-17; 676 on every ~05:50 UTC download 2026-10-25..29; 689 on 10-31..11-02; every 13:00–14:30 UTC download on 10-29 and 11-02 was complete, which is why the job moved to 13:00 UTC in [#144](https://github.com/OCHA-DAP/ds-cerf-supplement/pull/144)). The stored rows were kept. With #143 the run first re-downloads for up to an hour (`the feed has no rows for stored projects …` / `re-downloaded after N min …` lines), so red means the feed stayed incomplete that whole hour | `curl -o All.json https://cerfgms-webapi.unocha.org/v1/project/All.json` (~7 min) and count projects whose `projectsectors.projectsectors` is empty; once that's 0, repair with `rerun_tasks: ["refresh_mirrors"]` (nothing depends on it). Red every day with the same few codes = a project that really lost its rows: delete its stored rows by hand |
| `refresh_mirrors` red: `ERROR: MstPooledFund listed no pooled funds` | the CBPF fund list came back empty; nothing was fetched or loaded | `curl 'https://cbpfapi.unocha.org/vo2/odata/MstPooledFund?$format=json'`; rerun `refresh_mirrors` once it lists funds |
| Storm not matchable / issue stays open | storm not yet in `storms.ibtracs_storms` | check `storms-pipeline` freshness (`infrastructure/pipeline-registry.md`); recent-season storms lag |
| `match_storms` fails in `run_claude` | bad/absent model, `CLAUDE_CODE_OAUTH_TOKEN` missing from the `dsci` scope, or the CLI installer unreachable from the cluster | model input must be a *current* id (currently `claude-sonnet-5`; Claude API ids drift, check the models overview); token secret set on the repo |
| `run_claude` reports "timed out after N minutes" | research backlog too big for the budget | `--timeout-minutes` on the `run_claude` entry in `databricks.yml` (droughts 45, storms 20); prepare should be excluding open-issue/no-reply backlog |
| Writer step fails to save | job not on the Job Compute policy (no `DSCI_AZ_DB_DEV_*_WRITE` injected) | `policy_id` in `databricks.yml`; a `relation does not exist` across many jobs = wrong host secret, see [database.md](../infrastructure/database.md) |
| `deploy-site` install fails on `ocha-stratus` path | `[tool.uv.sources]` local path not in CI | install with `uv pip install --no-sources -e .` (pulls from PyPI) |
| `deploy-site` fails in `fetch_site_data` | `publish_site` hasn't uploaded yet / org `DSCI_AZ_BLOB_DEV_SAS` not visible | check the Databricks run; the workflow's 16:00 UTC backstop re-deploys whatever is on the blob |
| Site not updating | deploy cancelled by concurrency, or CDN cache | check `deploy-site` runs (concurrency group `pages`); cache-bust `data.json?x=…` |
| Duplicate CERF codes / scrambled matches | keying on `ApplicationID` (not unique) | always key on `ApplicationCode` |
