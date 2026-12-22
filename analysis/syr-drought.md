---
content_type: analysis
name: syr-drought
analysis_type: pre-framework
status: active
country_iso3: SYR
hazard: drought
summary: "Syria's droughts since 1984 ranked on rain, heat, soil moisture and crops, compared with CERF, pooled fund and UN appeal records, plus a check of forecast and early rainfall signals. Draft for feedback; no trigger or framework document, so not a framework."
data_sources: [CHIRPS, WFP, ERA5, MERRA-2, FAO-ASI, FAO-NDVI, SEAS5, ONI, FAOSTAT, FEWSNET, WorldPop, ESA-WorldCover, CODAB, HDX, CERF-allocations, CBPF-allocations, FTS]
feeds: []
surfaces:
  - {url: "https://ocha-dap.github.io/ds-aa-syr-drought/", kind: report, title: "CERF response to past droughts in Syria (draft for feedback)"}
  - {url: "https://book-aa-syria-drought.netlify.app/", kind: book, title: "Syria drought analysis book, 2025 (archived)"}
# --- source repo ---
source_repo: ocha-dap/ds-aa-syr-drought
source_branch: main
source_sha: e51db97
code_ref:
  - scripts/fetch.py
  - scripts/fetch_grids.py
  - scripts/analyse.py
  - scripts/build_site.py
  - pages/index.html
  - pages/app.js
  - docs/method-notes.md
depends_on: [seas5-skill]
discrepancies:
  - "[gap] No trigger, activation threshold, framework document, financing arrangement or action plan. The severity cut-offs (1 in 5, 1 in 3) label past seasons; they are not activation thresholds."
  - "[gap] The amount requested in OCHA's 2025 drought response plan comes from a summary and has not been checked against the plan (see `docs/method-notes.md`)."
  - "[gap] CERF and pooled fund records were classified by hand from their published descriptions. CERF has not confirmed that no allocation was labelled drought after the 2014, 2018 and 2025 droughts."
  - "[stale] archive/2025-book/02_era5.qmd selects Somalia, not Syria (`iso3 <- c(\"SYR\",\"SOM\")[2]`), so the archived ERA5 chapter does not hold Syria results. The current analysis does not use it."
extra:
  archived_book: "archive/2025-book/ holds the 2025 Quarto book (R) on the 2024/25 season, moved there unchanged in December 2026. It includes a Somalia ASI notebook (01_asi_somalia.qmd) that was never a chapter of the book."
visibility: public
last_synced: 2026-12-22
---

# Syria drought — analysis

> **Analysis, not a framework.** There is no Syria drought framework in the OCHA/CERF portfolio, no trigger and no pre-arranged funding. The published page is a draft for feedback.

> The canonical method and results are the code at `code_ref` and the published page; this page summarises them.

## What it is

A look at when Syria has been in drought since 1984, what CERF and other humanitarian funds allocated afterwards, and how early a drought could be seen coming. It was published in December 2026 as a single page: <https://ocha-dap.github.io/ds-aa-syr-drought/>. It replaces the 2025 Quarto book, which looked only at the 2024/25 season and is now archived.

## What was analyzed / findings

**Drought severity.** A season runs from November to April and is named by the year it ends in. Each season from 1984 to 2025 gets a return period (Weibull, (n + 1) / rank) for four factors: rainfall (SPI), temperature, root-zone soil moisture, and crops (FAO's ASI and NDVI combined, so that crops count once). Severity is the geometric mean of the four. National figures are weighted by cropland.

- **Severe droughts (1 in 5 or rarer):** 1989, 1999, 2008, 2014, 2018 and 2025. Of these, 1989, 2008 and 2025 hold in every version tested. The other three drop out when certain factors are left out.
- **Moderate droughts (1 in 3 to 1 in 5):** ten more seasons, including 2021. The harvest did not always suffer in them.

**Funding.** CERF labelled allocations as drought in 2008 and 2009. The page found none labelled that way after the severe droughts of 2014, 2018 and 2025. OCHA issued water crisis plans in 2021 and 2022 and a drought response plan in 2025. These are not separate appeals in the Financial Tracking Service, so a search of that service alone misses them.

**Early signals.** Each signal was set to its driest 8 of the 42 seasons and checked against the six severe droughts.

| signal | severe droughts flagged |
|---|---|
| ECMWF seasonal forecast, issued October, November or December | 3, 4 and 3 of 6 |
| Observed rain, November to January (known in early February) | 3 of 6 |
| Observed rain, November to February (known in early March) | 4 of 6 |

None of these flagged 2018, when rain was close to average. Eight seasons picked at random would flag about one. The signals were set and tested on the same seasons, so real performance would be lower. El Niño and La Niña are not a reliable guide on their own.

**First reading on feasibility.** An autumn forecast as an early alert, confirmed by observed rain to the end of January or February, looks most promising. With so few severe droughts to test on, this supports further work rather than a trigger.

**Method points worth reusing**

- A simple average of return periods lets one extreme decide: 2024 was the hottest season but otherwise normal, and would have counted as a severe drought.
- SPEI combines rain and heat, so it is shown but not counted next to them.
- WFP's governorate rainfall is CHIRPS v2. CHIRPS v3 is wetter, so the two should not be mixed in one comparison.

## Relation to frameworks

Standalone (`feeds: []`). Seasonal forecast skill and past forecasts come from the public data behind [seas5-skill](../apps/seas5-skill.md). For return period conventions see [return-periods](../methods/return-periods.md).

## Sources & status

- **Repo:** `ocha-dap/ds-aa-syr-drought`, branch `main`. Python, run with `uv`. All inputs are public and need no login. The team blob and database are not used.
- **Where it runs:** nowhere on a schedule. The scripts are run by hand, and a push to `main` that changes `pages/` redeploys the site.
- **Method choices and checks:** `docs/method-notes.md` in the repo. Reusable tables are in `data/processed/`.
- **Not covered:** river flow, groundwater, livestock, food prices, displacement and JRC ASAP.
- **2025 book:** `archive/2025-book/`, still online at <https://book-aa-syria-drought.netlify.app/>. It computed return periods for ASI and ERA5 rainfall by governorate for 2024/25, after FAO reported the worst drought in 36 years. Its introduction and summary were never written, and its ERA5 code is set to Somalia.
- **Status:** active, open for feedback.

## Open questions / known issues

- Which area, lead time and type of drought (rainfed crops or water supply) would an anticipatory approach target?
- Does CERF's own record confirm the funding findings?
- 2018 was a severe drought with near-average rain. What would have flagged it?
