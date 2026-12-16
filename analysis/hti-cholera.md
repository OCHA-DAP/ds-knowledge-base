---
content_type: analysis
name: hti-cholera
analysis_type: pre-framework
status: active
country_iso3: HTI
hazard: cholera
summary: Preliminary look (October–December 2026) at whether Haiti's commune-by-week cholera surveillance (MSPP/DELR 2013–2020, PAHO/OMS 2022–2026) could support a Haiti AA trigger, starting from the DRC cholera framework's 2026 revision, with a CERF cholera-allocation comparison. Not a framework in development; findings kept private for now
data_sources: [PAHO-cholera-surveillance, MSPP-DELR-cholera, CERF-allocations, CODAB, HDX, IOM-DTM, HURDAT2]
feeds: []
surfaces:
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/", kind: landing, title: "Haiti cholera (private-repo Pages landing page)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/analysis/", kind: book, title: "Haiti cholera: a first look at an anticipatory action trigger (Quarto book; private-repo Pages)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/explorer/", kind: app, title: "Haiti cholera: trigger explorer (private-repo Pages)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/surges/", kind: report, title: "Haiti cholera: surges, readiness and action (private-repo Pages)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/mechanism/", kind: report, title: "Haiti cholera: trigger mechanism, English and French (private-repo Pages)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/grid/", kind: report, title: "Haiti cholera: grid of commune and case numbers (private-repo Pages)", access: private}
  - {url: "https://literate-adventure-1glq4vr.pages.github.io/displacement/", kind: report, title: "Haiti cholera: displacement side study (private-repo Pages)", access: private}
# --- source repo ---
source_repo: ocha-dap/ds-aa-hti-cholera
source_branch: main
source_sha: bfe2452
code_ref:
  - src/hti_cholera/trigger.py
  - src/hti_cholera/load.py
  - src/hti_cholera/analysis.py
  - src/hti_cholera/delr.py
  - src/hti_cholera/surges.py
  - src/hti_cholera/mechanism.py
  - src/hti_cholera/grid.py
  - src/hti_cholera/displacement.py
  - tests/test_drc_reference.py
  - book/
  - pages/
depends_on: []
discrepancies: []
extra:
  method_source: "Trigger re-implemented in Python from OCHA-DAP/pa-aa-cod-infectious-disease main@a44d9a3 (the 2026 revision's L3 configuration: p98.8 pooled non-zero weekly suspected cases, >4x week-on-week rate rule, 3 consecutive alert weeks, 6-month same-unit and per-province spatial mutes). tests/test_drc_reference.py checks the port against saved outputs of the DRC code run on the Haitian data."
  data_access: "PAHO/OMS surveillance workbook shared with CHD in October 2026 and updated in November 2026 (aggregated, anonymised), committed in the private repo. MSPP/DELR cholera database (daily reports by treatment facility, January 2013 to April 2020) received in November 2026: raw file on the dev blob, commune-week table in the private repo. IOM DTM displacement tables on the dev blob only, because IOM's HDX terms do not allow redistribution. None of it is public."
visibility: internal
last_synced: 2026-12-16
---

# Haiti cholera — analysis

> **Analysis, not a framework.** A preliminary look at Haiti's cholera surveillance
> data for a possible anticipatory action trigger. It is not a framework in
> development, and there is no framework document. The write-up and its pages are on
> the private repository's Pages site (readers of `OCHA-DAP/ds-aa-hti-cholera` only).

## What it is

The DRC cholera framework's 2026 revision ([`cod-infectious-disease`](../frameworks/cod-infectious-disease/README.md))
applied to Haiti's cholera surveillance data, by commune and epi week, from two
records: MSPP/DELR's database (January 2013 to April 2020) and PAHO/OMS (September
2022 to November 2026: suspected and confirmed cases and deaths). It asks whether the
data are complete and long enough to support a trigger of that kind. It also compares
the trigger's would-have-activated history with CERF's cholera allocations to Haiti,
and sketches what an alert for cholera re-emerging after a quiet period would need.
Later pages look at other trigger designs built on counts of communes.

## What was analyzed / findings

Covered in the private book: data completeness and consistency, thresholds under
different baseline windows, would-have-activated onsets, a percentile sweep, the
CERF comparison, re-emergence, how national waves started, and what the gaps in the
record allow. The other private pages cover a trigger explorer, a definition of
national surges with a readiness and an action part, rules that count communes at a
level (including MSPP/DELR's commune red alert), a grid of commune and case numbers
scored on false alarms and lead time, and a side study of displacement by commune.
The findings are not summarised here while the content stays private; read the pages
or ask the team.

Method notes that hold regardless of the findings:

- Unit = commune (COD-AB admin 2, 140), department in place of DRC's province for
  the spatial mute (department adjacency from the COD-AB). Epi weeks start on Sunday
  (MMWR), so 2025 has 53 weeks.
- The DRC's rolling five-year baseline needs five years of record before each
  threshold, and the two records leave a gap from April 2020 to September 2022. The
  book compares the rule as written with pooled, expanding and shorter rolling
  baselines.
- MSPP/DELR reports cases by treatment facility, so its cases sit in the facility's
  commune, not the patient's commune of residence.
- The same-week order in the L3 spatial mute can change the activation count. The DRC
  code orders same-week onsets by health-zone code, inherited from
  `constrain_same_unit()`. The port reproduces that and offers a larger-outbreak-first
  alternative (`TriggerConfig.tie_break`).

## Relation to frameworks

Standalone. Uses the method of [`cod-infectious-disease`](../frameworks/cod-infectious-disease/README.md)
(2026-06-24 version) but does not feed it.

## Sources & status

- Repo: `ocha-dap/ds-aa-hti-cholera` (private). Python only; the book renders and
  deploys from `main` via `.github/workflows/pages.yml`, which refuses to deploy unless
  the Pages site is private.
- Data: PAHO/OMS workbook as received (`data/raw/`); MSPP/DELR database (see
  `data_access` above); CERF OneGMS snapshot; OCHA Haiti's national monthly series
  2010–2016 from HDX; department weekly series 2010–2019 from Lee et al. (2020); IOM DTM
  by commune (dev blob); tropical cyclone tracks from HURDAT2; COD-AB boundaries via
  FieldMaps.
- Status: preliminary, October–December 2026. Next steps depend on further data from
  PAHO/OMS and MSPP (listed in the book).
