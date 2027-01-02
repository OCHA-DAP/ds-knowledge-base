---
content_type: pipeline
name: glofas-mirror
type: dataset-ingest
status: live
deployment:
  platform: databricks-job   # run by hand; only a dev-target copy is in the pipeline registry
  resource_group: null
  jobs:
    - { name: "[dev adm_zarno1] GloFAS Reanalysis Mirror", ref: "831191715356880", schedule: "on-demand", status: live }   # DAB key glofas_reanalysis_mirror, dev target
inputs:
  - "Copernicus Early Warning Data Store (EWDS), dataset cems-glofas-historical: consolidated reanalysis, one netCDF request per year for the whole globe (about 2.5 GB a year)"
  - "ECMWF static maps: upstream area and local drain direction, per GloFAS version"
  - "blob: the other GloFAS version's q.zarr, read to check each file's version before loading"
outputs:
  - "blob:global/glofas/<v4|v5>/reanalysis/q.zarr: daily river discharge (cell, time), every land cell"
  - "blob:global/glofas/<v4|v5>/reanalysis/q.zarr/_loaded/<year>.json: one load record per year"
  - "blob:global/glofas/<v4|v5>/reanalysis/cells.parquet: one row per land cell"
  - "blob:global/glofas/<v4|v5>/reanalysis/bronze/: yearly netCDF files as served, and the request ledger _jobs.json"
  - "blob:global/glofas/<v4|v5>/reanalysis/static/: ECMWF static maps"
surfaces: []
dependencies:
  - "uv environment 'glofas' (pyproject.toml + uv.lock): zarr>=3.0.8, adlfs, azure-storage-blob, netCDF4, cdsapi"
  - "Databricks Job Compute (single node) policy 0017962FF5D1E3B9, Standard_DS3_v2, runtime 17.3"
  - "env: CDSAPI_KEY (shared team Copernicus key), or a Databricks secret named by the key_secret job parameter"
  - "env: STORAGE_ACCOUNT_<DEV|PROD>, DSCI_AZ_BLOB_<DEV|PROD>_SAS, DSCI_AZ_BLOB_<DEV|PROD>_SAS_WRITE"
  - "Slack failure webhook (pipeline-status channel)"
downstream:
  - "Intended: flood frameworks that set thresholds and return periods from the GloFAS reanalysis"
  - "ds-google-ai-climate-benchmarking (comparison of Google's flood forecasts with GloFAS)"
depends_on:
  - dbx-job-compute
source_repo: ocha-dap/ds-raster-pipelines
source_branch: main
source_sha: 51e566c
code_ref:
  - "run_glofas_mirror.py"
  - "databricks.yml"
  - "src/glofas/mirror.py"
  - "src/glofas/ewds.py"
  - "src/glofas/storage.py"
  - "docs/usage.md"
  - "docs/decisions/0004-glofas-reanalysis-mirror.md"
  - "docs/decisions/0005-glofas-in-its-own-uv-environment.md"
extra:
  reader: "ocha_stratus.glofas (ocha-stratus main, after release 0.1.9, as of 2026-12-31)"
  grid: "0.05 degree, 3000 x 7200, 6,221,926 land cells"
visibility: public
last_synced: "2027-01-01"
---

# GloFAS reanalysis mirror

> **To use the data, go to [Reading it](#reading-it).** You do not need a Copernicus
> key, a request or a download: the v4 record is on the dev blob.

## One-liner

*By hand: request each year of the GloFAS consolidated reanalysis from Copernicus → keep
the file → load it into one Zarr store per GloFAS version, holding daily discharge for
every land cell.*

The reanalysis is the model run over past weather (also called the historical simulation).
Thresholds and return periods come from it. It is not the forecast and not the reforecast:
see [What is not here](#what-is-not-here).

## Jobs & schedule

| job | ref | schedule | status |
|---|---|---|---|
| [dev adm_zarno1] GloFAS Reanalysis Mirror | `831191715356880` (DAB key `glofas_reanalysis_mirror`) | by hand | dev-target deployment; at the 2027-01-01 06:51 UTC [registry](../infrastructure/pipeline-registry.md) snapshot one run had succeeded (started about 12 h before) and another was in progress |

- Tasks: `static` → `init` → `run` → `status` (`status` runs even if `run` fails).
- Parameters: `mode`, `version`, `start_year`, `end_year` (the last three have no
  default), plus `allow_short_last_year`, `refresh_incomplete`, `skip_version_check`,
  `key_secret` and `protected_hours`.
- One run at a time, 12 h timeout on `run`, no retries. Run ten to fifteen years at a time.
- The registry shows no prod deployment. It also lists an older
  `[dev adm_zarno1] GloFAS v4 mirror` job (`748542173483203`), which is not defined in this
  repo's bundle. Use the job above.

## Inputs

- **EWDS** `cems-glofas-historical`, product type `consolidated`, one request per year for
  the whole globe. About 10 minutes of server time each, plus the queue.
- **ECMWF static maps** (upstream area, drain direction), one pair per version. The v5 host
  is plain `http`.
- **The other version's store** on the same blob, for the version check.

## Steps

1. `static`: fetch the maps and build `cells.parquet`. An existing index is never rebuilt.
2. `init`: create the empty store. A store of the expected shape keeps its data and gets
   any missing description attributes; any other shape is an error.
3. `run`, per year: request → stream to `bronze/` → check → load by latitude band → write
   the load record. Done steps are skipped, so a stopped run is started again with the same
   years.
4. `status`: per year, the request, the saved file and the load record.

`fetch` and `load` are the two halves of `run`, for use from the command line. All commands
are in [docs/usage.md](https://github.com/OCHA-DAP/ds-raster-pipelines/blob/main/docs/usage.md).
The layout and rejected alternatives are in
[ADR 0004](https://github.com/OCHA-DAP/ds-raster-pipelines/blob/main/docs/decisions/0004-glofas-reanalysis-mirror.md).

**Checks before a year is loaded:** consecutive days for that year, grid and cell
coordinates matching the index, missing values exactly on the sea cells, and the GloFAS
version. A file labelled as the other version is always refused. Where the other version's
store holds the same year, a file identical to it at any of the ten largest-catchment cells
is also refused; where it does not, a correctly labelled file is loaded on its label.

## Outputs

| Version | Where | Time axis | State |
|---|---|---|---|
| GloFAS v4 | dev blob, `global/glofas/v4/reanalysis/` | 1979-01-02 to 2026-01-01 | loaded with stamps 1979-01-02 to 2024-12-31 (built November 2026) |
| GloFAS v5 | dev blob, `global/glofas/v5/reanalysis/` | 1980-01-02 to 2031-01-01 | load state not verified; run `status` |

The v4 load figures come from the build and the v4 store predates this code's move into the
repo. GloFAS v5 became the operational system on 9 December 2026. Say which version a
number comes from: v4 and v5 give different discharge at the same cell.

Each version is its own store:

- `q.zarr`: `q` (cell, time), float32, m³/s, Zarr format 3, sharded. The v4 store is
  about 53 GB.
- `cells.parquet`: `cell`, `row`, `col`, `lat`, `lon`, `uparea_km2`, `downstream_cell`, `ldd`.
- `q.zarr/_loaded/<year>.json`: a day is only readable if its year has a record.
- `bronze/`: the yearly netCDF files as served, and `_jobs.json`.

### Reading it

Use `ocha_stratus.glofas`. It needs the Zarr extra and Python 3.11 or later:

```
uv add "ocha-stratus[zarr]"
```

The reader was merged to `ocha-stratus` main on 31 December 2026
([PR 34](https://github.com/OCHA-DAP/ocha-stratus/pull/34)), after release 0.1.9. If no
later release is out, install from main:

```
uv add "ocha-stratus[zarr] @ git+https://github.com/OCHA-DAP/ocha-stratus"
```

It reads with `DSCI_AZ_BLOB_DEV_SAS`, like the rest of stratus.

```python
import ocha_stratus as stratus

# 1. Find the cell. The cell under a gauge's coordinates is often a small tributary
#    beside the river, so look at the neighbours and pick the one whose upstream area
#    matches the gauge's catchment.
near = stratus.glofas.find_cells(lat=26.85, lon=87.15, search_cells=1)
print(near[["cell", "lat", "lon", "uparea_km2", "distance_km"]])

# 2. Read its daily discharge. Long format: cell, valid_time, discharge (m3/s).
df = stratus.glofas.load_reanalysis(3937844, start="2000-01-01")

# Many cells at once: every cell with at least 1,000 km2 upstream in a box.
cells = stratus.glofas.load_cells(bbox=(80, 26, 89, 31), min_uparea_km2=1000)
df = stratus.glofas.load_reanalysis(cells.cell, start="2010-01-01", end="2020-12-31")

# Which days are loaded.
stratus.glofas.get_reanalysis_coverage()
```

All four functions take `version` (default `"v4"`) and `stage` (default `"dev"`). As merged,
the reader accepts `"v4"` only and raises `ValueError` for `"v5"`, which has to be added to
its `VERSIONS` list once the v5 store exists.

### The part people get wrong

- **The time stamp is the end of the day's window.** The mean discharge over calendar day D
  is stamped D + 1. Nothing is shifted in the store or the reader. Subtract one day to line
  it up with a gauge record that stamps the day itself.
- **Pick the cell by upstream area, not by distance.** Neighbouring cells can differ by
  orders of magnitude. A coordinate given to one decimal sits on a cell edge and returns
  two or four cells.
- **A point in the sea raises.** It is never filled with a nearby cell.
- **Days that are not loaded raise.** `allow_unloaded=True` returns them as NaN instead.
- **v4's 2024 is one day short.** Its file ended at the 2024-12-31 stamp, so 2025-01-01 is
  missing. Loading 2025 needs 2024 requested again first (`refresh_incomplete`, starting at
  2024).
- **Large reads are refused before they start.** The default limit is 100 million rows
  (cells by days); raise `max_rows` only on a machine with the memory.

### What is not here

- **The reforecast** (the forecast replayed for past issue dates), which is what a
  trigger's skill is measured on. A v5 reforecast mirror is a separate decision: cells with
  at least 250 km² upstream, lead times 1 to 15 days
  ([issue](https://github.com/OCHA-DAP/ds-google-ai-climate-benchmarking/issues/6)).
- **The live forecast**, which is what a trigger fires on. The monitoring pipelines
  request it from Copernicus themselves.
- **A prod copy.** The pipeline accepts `--mode prod`, but whether to keep one is undecided.

## Dependencies

- Its **own uv environment** (`uv sync --group glofas`) and entry point
  `run_glofas_mirror.py`. The repo's other pipelines are pinned to Zarr 2, so do not
  register GloFAS in `run_pipeline.py`
  ([ADR 0005](https://github.com/OCHA-DAP/ds-raster-pipelines/blob/main/docs/decisions/0005-glofas-in-its-own-uv-environment.md)).
  The job's library pins must match `uv.lock`; a test checks this. Its tests are in
  `tests_glofas/`, with their own CI job.
- **The shared Copernicus key.** EWDS serves one request per key at a time, and monitoring
  pipelines such as [som-floods-monitoring](som-floods-monitoring.md) also use EWDS. The
  mirror keeps at most two of its requests on the key, counted from the key's own list, and
  submits none between 09:30 and 16:00 UTC by default
  ([issue 96](https://github.com/OCHA-DAP/ds-raster-pipelines/issues/96)). Do not start a large GloFAS download of your
  own on the shared key in those hours.
- Blob credentials and the key are injected by the Job Compute policy.
- Run it in Azure: uploads from a laptop crawl.

## Failure modes & debugging

Logs: the job run's task output; cluster logs in `dbfs:/cluster-logs`. Failures notify the
team's pipeline-status Slack channel.

- **Start with `status`:** `uv run --group glofas python run_glofas_mirror.py status
  --version v4 --mode dev --start-year 1979 --end-year 2025`.
- **Check the `run` task, not only the run's overall result.** `status` is the only final
  task and runs even after a failure, so Databricks may show the run as succeeded with
  failures.
- **A year has a file in `bronze/` but no load record:** it was refused by a check or
  stopped part-way. Readers do not see it. Read the error, then run that year again.
- **"not requesting again":** three requests have been made for that year. Look at them on
  the EWDS site, then remove the year from `bronze/_jobs.json`.
- **Nothing is being requested:** either it is inside the protected hours, or other mirror
  requests already fill the two places on the key.
- **A request is stuck:** one *running* for over 6 h is dismissed and made again. One only
  *queued* is left alone. The protected hours stop new submissions, not requests already
  queued, which can still be ahead of monitoring.
- **Version check fails:** EWDS can serve one version under the other's name.
  `skip_version_check` is only for a file with no label and nothing to compare with.
- **"Required Content-Range response header is missing" on a read:** the store was written
  with the shard index at the end. Do not rebuild with Zarr's default.
- **Never load two years at once from separate places.** The job allows one run, but that
  does not stop a command-line run or another deployed copy from rewriting the same shards.
- **Deploying to the prod target sets `mode=prod`**, which writes to the prod blob. The dev
  target sets `mode=dev`. The job clones `git_branch` (default `main`) on each run, and a
  dev copy may have been deployed with another branch.
- **The time axes end.** v5's ends 2031-01-01 and has to be extended by hand before then.
  v4's ends 2026-01-01, so 2025 is the last year it can take; later years are refused.

## Downstream consumers

- Flood frameworks that set thresholds and return periods from the GloFAS reanalysis are
  the intended users. No framework or pipeline page records reading the mirror yet.
- `ds-google-ai-climate-benchmarking`: comparison of Google's flood forecasts with GloFAS.
- Readers go through [ocha-stratus](../infrastructure/libs/ocha-stratus.md).

## Licence

CEMS-FLOODS datasets licence. Credit the Copernicus Emergency Management Service on
anything published from this data.
