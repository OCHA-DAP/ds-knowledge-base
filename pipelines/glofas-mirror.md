---
content_type: pipeline
name: glofas-mirror
type: dataset-ingest
status: live
deployment:
  platform: databricks-job   # dev-target deployment, no schedule: started by hand
  resource_group: null
  jobs:
    - { name: "GloFAS Reanalysis Mirror", ref: "dbx:831191715356880 (databricks.yml:glofas_reanalysis_mirror)", schedule: "on-demand", status: "deployed to the dev target as [dev adm_zarno1] GloFAS Reanalysis Mirror, data-mode dev; first seen 2027-01-01" }
inputs:
  - "Copernicus Early Warning Data Store (EWDS), dataset cems-glofas-historical: consolidated reanalysis, one request per year for the whole globe, netCDF (about 2.6 GB a year)"
  - "ECMWF static maps: upstream area and local drain direction, per GloFAS version"
outputs:
  - "blob:global/glofas/v4/reanalysis/q.zarr (dev): daily river discharge, every land cell, stamps 1979-01-02 to 2024-12-31"
  - "blob:global/glofas/v4/reanalysis/cells.parquet (dev): one row per land cell"
  - "blob:global/glofas/v4/reanalysis/bronze/ (dev): the yearly netCDF files as served, and the request ledger"
  - "blob:global/glofas/v5/reanalysis/ (dev): no load confirmed as of 2027-01-01"
dependencies:
  - "zarr>=3 (the store is Zarr format 3 with sharding), adlfs, netCDF4, cdsapi; a separate uv environment in ds-raster-pipelines"
  - "env: CDSAPI_KEY (the team's shared Copernicus key, injected by the Job Compute policy)"
  - "env: STORAGE_ACCOUNT_DEV, DSCI_AZ_BLOB_DEV_SAS, DSCI_AZ_BLOB_DEV_SAS_WRITE"
downstream:
  - "Flood frameworks that set thresholds and return periods from the GloFAS reanalysis"
  - "ds-google-ai-climate-benchmarking (the comparison of Google's flood forecasts with GloFAS)"
depends_on: []
source_repo: ocha-dap/ds-raster-pipelines
source_branch: main
source_sha: 0cb7425
code_ref:
  - "src/glofas/mirror.py"
  - "src/glofas/ewds.py"
  - "src/glofas/storage.py"
  - "docs/decisions/0004-glofas-reanalysis-mirror.md"
extra:
  reader: "ocha_stratus.glofas (ocha-stratus main, after release 0.1.9)"
  grid: "0.05 degree, 3000 x 7200, 6,221,926 land cells"
visibility: public
last_synced: "2026-12-31"
---

# GloFAS reanalysis mirror

> **To use the data, go to [Reading it](#reading-it).** You do not need a Copernicus
> key, a request or a download: the whole record is on the dev blob.

## One-liner

*By hand, once per GloFAS version and then once a year: request each year of the GloFAS
consolidated reanalysis from Copernicus → keep the file → load it into one Zarr store
holding daily discharge for every land cell.*

The reanalysis is the model run over past weather (also called the historical simulation).
Thresholds and return periods come from it. It is not the forecast and not the reforecast:
see [What is not here](#what-is-not-here).

## What is there

| Version | Where | Loaded | State |
|---|---|---|---|
| GloFAS v4 | dev blob, `global/glofas/v4/reanalysis/` | stamps 1979-01-02 to 2024-12-31 | live since November 2026 |
| GloFAS v5 | dev blob, `global/glofas/v5/reanalysis/` | not confirmed | code merged 31 December 2026 ([ds-raster-pipelines PR 95](https://github.com/OCHA-DAP/ds-raster-pipelines/pull/95)). The job has been run since (see [Jobs & schedule](#jobs--schedule)), but which version it loaded is not recorded here: check with the `status` step. The reader takes `"v5"` once the store exists |

Each version is its own store, with the same layout:

- `q.zarr`: `q` (cell, time), float32, m³/s. 6,221,926 land cells by one column per day.
- `cells.parquet`: one row per land cell: `cell`, `row`, `col`, `lat`, `lon`,
  `uparea_km2`, `downstream_cell`.
- `q.zarr/_loaded/<year>.json`: one record per loaded year. A day is only readable if its
  year has a record.
- `bronze/`: the yearly netCDF files as Copernicus served them.

GloFAS v5 became the operational system on 9 December 2026. Say which version a number
comes from: v4 and v5 give different discharge at the same cell.

## Reading it

Use `ocha_stratus.glofas`. It needs the Zarr extra and Python 3.11 or later:

```
uv add "ocha-stratus[zarr]"
```

The reader was merged to `ocha-stratus` main on 31 December 2026
([PR 34](https://github.com/OCHA-DAP/ocha-stratus/pull/34)) and is in releases after
0.1.9. Until one is out, install from main:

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

All four functions take `version` (default `"v4"`) and `stage` (default `"dev"`).

## The part people get wrong

- **The time stamp is the end of the day's window.** `valid_time` is the stamp GloFAS
  gives the value: the mean discharge over calendar day D is stamped D + 1. Nothing is
  shifted in the store or the reader. Subtract one day to line it up with a gauge record
  that stamps the day itself.
- **Pick the cell by upstream area, not by distance.** Neighbouring cells can differ by
  orders of magnitude. `find_cells` returns `uparea_km2` with every cell for this reason.
  A coordinate given to one decimal sits on a cell edge and returns two or four cells.
- **A point in the sea raises.** It is never filled with a nearby cell.
- **Days that are not loaded raise.** The time axis runs past what is loaded.
  `allow_unloaded=True` returns them as NaN instead.
- **v4's 2024 is one day short.** Its file ended at the 2024-12-31 stamp, so 2025-01-01 is
  missing and 2025 is not loaded. The pipeline refuses to load 2025 until 2024 has been
  requested again.
- **Large reads are refused before they start.** A call may return 100 million rows
  (cells by days) by default; raise `max_rows` only on a machine with the memory.

## What is not here

- **The reforecast** (the forecast replayed for past issue dates), which is what a
  trigger's skill is measured on. A v5 reforecast mirror is planned: cells with at least
  250 km² upstream, lead times 1 to 15 days
  ([decision](https://github.com/OCHA-DAP/ds-google-ai-climate-benchmarking/issues/6)).
- **The live forecast**, which is what a trigger fires on. The monitoring pipelines
  request it from Copernicus themselves.
- **A prod copy.** Dev only, by decision, while only analysis reads it.

## Jobs & schedule

| job | ref | schedule | status |
|---|---|---|---|
| GloFAS Reanalysis Mirror | `dbx:831191715356880` (`databricks.yml:glofas_reanalysis_mirror` in `ds-raster-pipelines`) | by hand | deployed to the dev target as `[dev adm_zarno1] GloFAS Reanalysis Mirror`, `data-mode=dev`, single-node job compute |

The deployment was first seen on 1 January 2027
([#926](https://github.com/OCHA-DAP/ds-knowledge-base/issues/926)). That morning's
[registry](../infrastructure/pipeline-registry.md) snapshot had one successful run and a
later one still going.

<!-- TODO: confirm which GloFAS version and years those runs loaded, then update the v5 row in "What is there" and the v5 line in `outputs`. -->

The v4 store was built in November 2026 by an earlier version of the same code, run from
a script in `ds-google-ai-climate-benchmarking`.

## Steps

`static` (ECMWF maps → `cells.parquet`) → `init` (the empty store) → `run` (per year:
request, save the file, load it, write the record) → `status`. Every step is skipped if
already done, so a stopped run is started again with the same years. Design and rejected
layouts: [ADR 0004](https://github.com/OCHA-DAP/ds-raster-pipelines/blob/main/docs/decisions/0004-glofas-reanalysis-mirror.md).

## The shared Copernicus key

Copernicus serves one request per key at a time, and the monitoring pipelines use the
same key. The pipeline therefore keeps at most two requests there, counted from the key's
own list, and makes none between 09:30 and 16:00 UTC, when monitoring asks for the day's
forecast ([ds-raster-pipelines issue 96](https://github.com/OCHA-DAP/ds-raster-pipelines/issues/96)).
Do not start a GloFAS download of your own on the shared key in those hours.

## Failure modes & debugging

- `status --version v4 --mode dev --start-year 1979 --end-year 2025` prints, per year,
  the request, the saved file and the load record.
- A year with a file in `bronze/` and no load record was refused by a check or stopped
  part-way. Readers do not see it. Run `run` again for that year.
- "Required Content-Range response header is missing" on a read means a store written
  with the shard index at the end. This one has it at the start; do not rebuild it with
  Zarr's default.

## Licence

CEMS-FLOODS datasets licence. Credit the Copernicus Emergency Management Service on
anything published from this data.
