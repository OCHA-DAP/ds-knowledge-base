---
content_type: analysis
name: google-flood-benchmark
analysis_type: exploratory
status: active
country_iso3: global
hazard: flood
summary: "Benchmark of Google's November 2026 flood model (GRRR 2026 reanalysis and reforecast) against the model each OCHA/CERF flood framework was designed on: each framework's own gauge test rerun on both models, a year-by-year ledger against EM-DAT and CERF, and both reanalyses against the humanitarian record in every country CERF has funded a flood rapid response in. Deliverable 1 of the Google.org AA grant. Published as a site generated from committed result tables."
data_sources: [Google-GRRR, GloFAS, EM-DAT, CERF, HydroBASINS, SWALIM, GRDC]
feeds: []
surfaces:
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/", kind: landing, title: "Google flood model benchmark — site landing page"}
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/benchmark/", kind: report, title: "Google's 2026 flood model against the models our frameworks were built on — results"}
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/stations/", kind: report, title: "Station audit — which Google sub-basin each station is compared on, with a map per station"}
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/points/", kind: report, title: "Point audit — the matched river points of the country evaluation, country by country"}
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/outline/", kind: report, title: "Flood model benchmark paper outline (tables and figures generated)"}
  - {url: "https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/data/", kind: download, title: "Google flood model benchmark — every results table with its provenance"}
# --- source repo ---
source_repo: ocha-dap/ds-google-ai-climate-benchmarking
source_branch: reproducible-site
source_sha: 6d97f4b
code_ref:
  - "scripts/pipeline.py — the stages from sources to site (coverage, stations, proxy, rescore, ledger, impact, site)"
  - "scripts/provenance.py + results/MANIFEST.json — every results table with its hash, script, commit and inputs"
  - "reference/frameworks.toml, reference/review.toml, reference/sources.toml — framework facts with quoted public sources, pinned to the commits they were read at; scripts/check_reference.py checks them"
  - "scripts/stations.py, scripts/basins.py, scripts/map_stations.py — the station-to-basin rule and the one station table"
  - "scripts/rescore_*.py, scripts/gauge_tests.py — each framework's own gauge test on each model"
  - "scripts/year_ledger.py, scripts/incumbents.py — year by year per framework against EM-DAT and CERF"
  - "scripts/impact_eval/ — GRRR 2026 and GloFAS v4 against the impact record, country by country"
  - "scripts/site/ — the Pages site, generated from results/ and reference/"
depends_on: []
discrepancies:
  - "[gap] The repository's default branch is still empty: the work sits on branch `reproducible-site` (pull request 4, stacked on `glofas-mirror`, `rescore` #3, `proxy-check` #2 and `initial-work` #1) and the site deploys from that branch until it is merged. Re-point `source_branch` to `main` once merged."
  - "[gap] Every comparison is reanalysis against reanalysis. No GloFAS reforecast is held, so nothing here tests a forecast at lead time."
  - "[gap] Not done: whether the points a model flags lie in the admin units EM-DAT names for that year's floods."
extra:
  google_release: "distributed_model_2026_11 (GRRR 2026), read anonymously from gs://flood-forecasting/hydrologic_predictions/; the earlier bucket model_id_8583a5c2_v0 is GRRR 2023"
  incumbent: "the model a framework's design was scored on, not what is live today (repo decision 0007); for Somalia one model per season"
  blob: "dev projects/ds-google-ai-climate-benchmarking/{raw,processed}/ — dated copies of the CERF feed and the Somalia spoke's published tables, the GloFAS extension from EWDS, the per-country pulls of the country evaluation"
  mirror: "the GloFAS v4 reanalysis mirror on the team blob (global/glofas/v4/reanalysis/) was built for this work; repo decision 0003"
visibility: public
last_synced: "2026-12-07"
---

# Google's 2026 flood model against the framework models — analysis

> **Analysis, not a framework.** A benchmark of a forecast source across the flood frameworks,
> so a decision to keep, add or switch models can cite evidence. It supports the frameworks; it
> is not one.

## What it is

Deliverable 1 of the Google.org anticipatory action grant: an independent evidence base on where
Google's AI flood model adds value across the CERF portfolio. It compares the November 2026
release (GRRR 2026) with the model each OCHA/CERF flood framework was designed on, from two
sides: at the frameworks' own gauges, and against the record of people affected and CERF
allocations.

The results are a site, not a document: <https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/>.
Every number on it comes from a committed table and every statement in its text is tied to a
check on those tables, so **read the numbers there, not here**. This page says what the work is
and where its parts are.

## What was analyzed / findings

Four pieces, each a stage of `scripts/pipeline.py`:

- **The release.** What `distributed_model_2026_11` holds, basins per portfolio country, missing
  values, and whether the reanalysis can stand in for the reforecast at each trigger station.
- **Gauge tests.** Each framework's own gauge evaluation (Somalia, Nepal, Chad, Bangladesh, and a
  GRDC test for Nigeria) rerun through the same code on the model the framework was designed on
  and on GRRR 2026. Each station is compared on the framework's own Google basin where it has one,
  else on the basin its GloFAS cell falls in, checked by drainage area (repo decision 0006).
- **Year ledger.** Per framework and year: its own backtest, the incumbent, GRRR 2026 and the
  observed record flagged by one rule, against EM-DAT people affected and CERF flood funding.
- **Country evaluation.** GRRR 2026 and GloFAS v4 at about 75,000 matched river points in every
  country CERF has funded a flood rapid response in, against EM-DAT and CERF allocation years.

Headline as of 7 December 2026, in words. The results page answers two questions, each Google's
model against GloFAS (repo decision 0011). If a framework swapped GloFAS for Google's model, would
it be better? No overall gain: at the frameworks' own gauges it does better in Chad and in
Somalia's Deyr season, worse in Bangladesh and no better in Nepal. Across every country CERF has
funded a flood response in, which model is closer to what happened? Google's, by a small margin.
Nigeria's action trigger and Somalia's Gu windows already run on Google's model, and what its
November 2026 update changed for them is an appendix of the results. The results page carries the
numbers and their intervals.

## Relation to frameworks

It reads the flood frameworks and reruns their evaluations; it changes none of them. What each
trigger reads, its backtest years, return periods and leads are quoted from the framework pages
here and from the spoke repositories into the benchmark's `reference/` folder, each with the
passage it was read from. That reading found three typed facts that did not match their sources
and one comparison (Somalia) made against a model the adopted design does not use in Gu.

Two mechanisms read Google directly and are affected by Google's move of its live service to the
new model on 30 November 2026: [Nigeria 2026](../frameworks/nga-flooding/2026-07-27.md) and the
[Somalia mechanism](som-flooding-multisource.md) (monitoring:
[som-floods-monitoring](../pipelines/som-floods-monitoring.md)). Each spoke replayed its own trigger
on the new model in November 2026; the results page cites both replays and checks its own numbers
against them.

## Sources & status

- Repo: [OCHA-DAP/ds-google-ai-climate-benchmarking](https://github.com/OCHA-DAP/ds-google-ai-climate-benchmarking),
  branch `reproducible-site` until merged. Its README has the three layers (`results/`,
  `reference/`, the generated site) and the rules its CI enforces; decisions 0005 to 0011 record why.
- A code review of the analysis code on 3 December 2026 found ten problems. All were fixed and the
  affected tables rerun on 4 December; pull request 4 lists what moved.
- On 7 December 2026 an eleventh problem was found and fixed, and the tables rerun: where a flood
  level was one of the record's own values, the year holding it was counted or dropped by rounding.
  Both answers above stand in words. The pooled result at the frameworks' own thresholds against
  CERF years, which had counted against Google's model, is now within noise.
- On 7 December 2026 the results page was reframed as the two questions above. No table changed:
  the earlier summary pooled comparisons against GloFAS, against Google's earlier model and against
  an observed gauge, and the page now separates them.
- Rerun: `uv run scripts/pipeline.py` (about 15 minutes; team blob and shared drive). Build the
  site alone: `uv run --only-group site scripts/site/build.py` (no credentials).
- Third-party sources: [EM-DAT](../infrastructure/datasets/emdat.md) (the manually refreshed blob
  snapshot; its date is recorded with every table that uses it) and the public
  [CERF OneGMS feed](../infrastructure/datasets/cerf-onegms.md) (a dated copy on the project blob).
- Active. Next: a forecast-level test once a GloFAS reforecast is held; co-location of flagged
  points with the admin units EM-DAT names.
