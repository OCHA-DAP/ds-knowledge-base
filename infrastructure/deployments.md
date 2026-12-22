---
content_type: infrastructure
last_reviewed: "2026-06-29"   # bump when a human verifies the page is still accurate
---

# Deployments — runtime registry

Where things actually **run**. Generated/refreshable from the platforms; cross-linked to repos. App pages and pipeline pages should link here (and carry their own `deployment` block).

## Azure web apps

Resource group **`IMB-CHD-DataScience-EastUS2`** (OCHA-PROD). ~28 apps (this hand table lags — `az` is the source of truth; **`scripts/check_infra_drift.py`** now diffs the live estate against a committed baseline and flags new/removed/reconfigured apps). App `chd-<x>` generally maps to repo `<x>` (or `<x>` minus/plus `-app`).

| app | state | repo | url |
|---|:--:|---|---|
| CERF-3RM | Running | `ds-cerf-3rm-app` | https://cerf-3rm.azurewebsites.net |
| DataScienceFTP | Running | `ds-cma-datasharing` | https://datascienceftp-dvf6gdfbcggaf7b5.eastus2-01.azurewebsites.net |
| chd-demo | Running | — | https://chd-demo-dxh9adanachxfegp.eastus2-01.azurewebsites.net |
| chd-ds-aa-extract | Running | — (unidentified — see note) | https://chd-ds-aa-extract.azurewebsites.net (401 without a site token) |
| chd-ds-aa-hti-hurricanes-app | Running | `ds-aa-hti-hurricanes-app` | https://chd-ds-aa-hti-hurricanes-app.azurewebsites.net |
| chd-ds-ait-report-status | Running | — (unidentified — see note) | https://chd-ds-ait-report-status.azurewebsites.net |
| chd-ds-data-validation | **Stopped** | `ds-app-data-validation` | https://chd-ds-data-validation-fhfyfahyb7gaa6a7.eastus2-01.azurewebsites.net |
| chd-ds-demos | **Stopped** (its slots run, see note) | `ds-seasonal-bulletin` (slots `bulletin`, `bulletin-dev`); also hosts slots `cirv` (`ds-cirv-automation`) and `rainy-season` (unidentified) | https://chd-ds-demos-h7feecemach7cchk.eastus2-01.azurewebsites.net |
| chd-ds-floodexposure-monitoring | Running | `ds-floodexposure-monitoring` | https://chd-ds-floodexposure-monitoring.azurewebsites.net |
| chd-ds-geospatial-impact-viewer | Running | `ds-geospatial-impact-estimates` | https://chd-ds-geospatial-impact-viewer.azurewebsites.net |
| chd-ds-glb-tropicalcyclones-app | Running | `ds-glb-tropicalcyclones-app` | https://chd-ds-glb-tropicalcyclones-app.azurewebsites.net |
| chd-ds-ipc-cerf | **Stopped** | — | https://chd-ds-ipc-cerf-bsadf9atbhhdcdcq.eastus2-01.azurewebsites.net |
| chd-ds-rosea-ipc | **Stopped** | — | https://chd-ds-rosea-ipc-h4h3bgdvd6ekaqcp.eastus2-01.azurewebsites.net |
| chd-ds-seas5-skill | Running | `ds-seas5-skill` | https://chd-ds-seas5-skill.azurewebsites.net |
| chd-ds-seas5-viz | Running | `ds-seas5-viz` | https://chd-ds-seas5-viz-cycyb5daanfvcrcm.eastus2-01.azurewebsites.net |
| chd-ds-storms-alerts | Running | `ds-storms-alerts` | https://chd-ds-storms-alerts.azurewebsites.net |
| chd-ds-storms-explore | Running | — | https://chd-ds-storms-explore-dzgnb8crc8fsfgee.eastus2-01.azurewebsites.net |
| chd-github-runner | Running | — | https://chd-github-runner-daascrgxgmatgdhr.eastus2-01.azurewebsites.net |
| chd-pa-aa-fji-storms-app | Running | `pa-aa-fji-storms-app` | https://chd-pa-aa-fji-storms-app.azurewebsites.net |
| chd-pa-aa-nga-cholera | Running | `pa-aa-nga-cholera` | https://chd-pa-aa-nga-cholera.azurewebsites.net |
| dev-testaccess | Running | — | https://dev-testaccess-c3cbfhcwa0h4crbb.eastus2-01.azurewebsites.net |
| ds-aa-bgd-cyclone-monitoring | Running | — | https://ds-aa-bgd-cyclone-monitoring-axc8gdejhwfrd6hy.eastus2-01.azurewebsites.net |
| ds-aa-cerf-allocations | Running | `ds-aa-cerf-global-trigger-allocations` (image source unconfirmed) — CERF AA financial exposure dashboard, **current** version; [apps page](../apps/cerf-global-trigger-allocations-app.md) | https://ds-aa-cerf-allocations-ajebgpgwaebte2bw.eastus2-01.azurewebsites.net |
| listmonk-demo | Running | — | https://listmonk-demo-afhcg8e2hde0fxca.eastus2-01.azurewebsites.net |
| chd-ds-kb-mcp | Running | `ds-knowledge-base` (`mcp_server/`) | https://chd-ds-kb-mcp.azurewebsites.net/mcp |
| chd-ds-kb-mcp-internal | Running | `ds-knowledge-base` (`mcp_server/`) + internal Drive corpus | https://chd-ds-kb-mcp-internal.azurewebsites.net/mcp |
| chd-ds-kb-chat | Running | `ds-kb-chatbot` (separate repo) | https://chd-ds-kb-chat.azurewebsites.net |

**New 2026-09-15** (flagged by `check_infra_drift.py`, [#620](https://github.com/OCHA-DAP/ds-knowledge-base/issues/620)): **`chd-ds-aa-extract`** — a Node 22 (`NODE|22-lts`) Linux app, `Running`, on the **shared `DsciAppServicePlan`** (the memory-constrained P0v3 plan below — unlike `chd-ds-ait-report-status`, this one *does* add to that pressure). It is **not** an open page: `/` returns **401 `{"error":"bad site token"}`** (an app-level shared-secret gate, not App Service Easy Auth — `/.auth/me` 401s the same way), so it's an API/service rather than a browsable dashboard. The one unauthenticated endpoint, `/health`, returns **`{"ok":true,"db":true,"llm":true}`** — i.e. it holds a database connection *and* an LLM dependency, which with the `aa-extract` name reads as **LLM-based extraction over AA material**. **Owner/repo not identified**: there is no public `OCHA-DAP/ds-aa-extract` repo (404) and nothing in this KB references an `aa-extract` component.

<!-- TODO: confirm who owns chd-ds-aa-extract, its source repo (likely private), what it extracts and
into which DB/schema, and which LLM provider it calls. If it is a real pipeline/app it needs its own
KB page (pipelines/ or apps/) and a `deployment` block; if it is a throwaway trial, say so here and
stop the app — it sits on the memory-constrained shared plan. -->

**New 2026-08-29** (first flagged by `check_infra_drift.py`): **`chd-ds-ait-report-status`** — a Node 22 (`NODE|22-lts`) Linux app, `Running`, on **`DsciAppServicePlan-Dev`** (the B2 dev plan used by the KB MCP apps — *not* the memory-constrained shared `DsciAppServicePlan`, so it doesn't add to the pressure described below). Its landing page identifies itself as *"AIT Report Status — auth test" / "Entra ID authentication test page"*, i.e. it reads as a **trial of App Service Easy Auth (Entra ID)** — the org-login gating that this KB records elsewhere as blocked on an Entra **app registration** ([static-data-apps](../methods/static-data-apps.md), [mcp_server/DEPLOY.md](../mcp_server/DEPLOY.md), [apps/chd-pa-aa-nga-cholera](../apps/chd-pa-aa-nga-cholera.md)). **Owner/repo not identified**: there is no public `ds-ait-report-status` repo, and the only `ait`-named repo in the KB is the internal, deployment-less [`ds-ait-lngo-research`](../analysis/ait-lngo-research.md).

<!-- TODO: confirm who owns chd-ds-ait-report-status, its source repo, and whether the Entra app
registration actually got created. If it did, the "blocked on an Entra app registration" claims in
methods/static-data-apps.md, apps/chd-pa-aa-nga-cholera.md and mcp_server/DEPLOY.md are stale and
should be updated (one home per fact: the constraint lives in static-data-apps.md). -->

<!-- TODO: this hand table also still omits two apps present in `.infra-baseline.json`:
`chd-ds-cub-trigger` and `chd-ds-seasonality` (both Running, PYTHON|3.11, DsciAppServicePlan-Dev). -->

**`chd-ds-demos` is the team's slot host (checked 2026-11-17).** Since 2026-10-15 team accounts can't create new web apps, so new apps go in as **deployment slots** on an existing app ([recipe](../methods/static-data-apps.md#self-serve-alternative-deploy-into-the-shared-app-service-plan)). `chd-ds-demos` itself is stopped (its own URL returns 403), but all four of its slots are Running on `DsciAppServicePlan` and return 200: `bulletin` and `bulletin-dev` (the [seasonal bulletin](../pipelines/seasonal-bulletin.md)), `rainy-season` (an ERA5 rainy-season marimo app, `marimo run examples/era5_rainy_seasons.py`), and `cirv` (the [CIRV app](../apps/cirv-app.md), created 2026-11-17). `az webapp deployment slot list -n chd-ds-demos -g IMB-CHD-DataScience-EastUS2 -o table` lists them. `check_infra_drift.py` fingerprints apps only, so new slots don't show up as drift.

<!-- TODO: identify the source repo and owner of the chd-ds-demos `rainy-season` slot (title "ERA5 Rainy Season"); follow-up in ds-knowledge-base-internal/infrastructure/db-network-access.md. -->

**Stopped 2026-08-06** (adm.hker1, per the Azure activity log — presumably to free `DsciAppServicePlan` memory, see below): `chd-ds-data-validation`, `chd-ds-demos`, `chd-ds-ipc-cerf`, `chd-ds-rosea-ipc`. The apps still exist (URLs 403 while stopped) and can be restarted with `az webapp start -n <app> -g IMB-CHD-DataScience-EastUS2`.

The **public KB MCP connector** (`chd-ds-kb-mcp`) is the team's remote MCP server — authless,
KB + code-nav tools over this public repo, no creds. Add it in claude.ai (Team) as a custom
connector. **`chd-ds-kb-mcp-internal`** is the same server with **infra on** (read-only
`run_sql`/`list_blobs`/`read_blob`) + internal Drive extracts, locked by `KB_MCP_AUTH=token`
(401 without the bearer). **`chd-ds-kb-chat`** is the password-gated web chatbot (Max-plan billed
via headless `claude -p`): `/` = public KB; `/private` = KB + Drive + DB + sandboxed `run_python`
via the internal MCP, plus WebSearch/WebFetch. Model is set per tier via
`KB_CHAT_{PUBLIC,PRIVATE}_MODEL` (default `KB_CHAT_MODEL=sonnet`; the private tier runs `fable`
— Fable 5.1 — for stronger multi-step SQL/analysis reasoning, since 2026-09-14; Max-plan billed,
so the cost is quota, not dollars). Details: [mcp-connectors.md](mcp-connectors.md); chatbot
source is the private [`OCHA-DAP/ds-kb-chatbot`](https://github.com/OCHA-DAP/ds-kb-chatbot)
repo (deployed from a laptop with `deploy/azure-webapp.sh deploy` — no CI deploy path, same
constraint as the MCP apps).

Note: `chd-pa-aa-nga-cholera` is not a live server app — it's a **static Quarto book** (the BAY cholera analysis, `_book/` served via `pm2 serve`) deployed into the shared `DsciAppServicePlan`. This is the self-serve alternative to a Static Web App (which we can't create); see [methods/static-data-apps.md](../methods/static-data-apps.md#self-serve-alternative-deploy-into-the-shared-app-service-plan). Password-gated (client-side) pending Entra Easy Auth.

_Refresh:_ `az webapp list --resource-group IMB-CHD-DataScience-EastUS2 -o table`
_Drift check:_ `az login && python scripts/check_infra_drift.py --update-baseline` (also covers Databricks/GHA pipelines via the registry; via `infra-drift.yml`, dormant in CI until `AZURE_CREDENTIALS` exists — runs daily from a local launchd checkout instead).

### One shared App Service Plan — `DsciAppServicePlan` (memory-constrained)

Nearly all of these apps run on a **single shared plan, `DsciAppServicePlan`** (SKU **P0v3**, 1 instance, **~4 GB RAM**, ~22 apps). It is the SWA-RBAC workaround: the team can't create new Azure resources, so web apps are deployed *into* this one pre-existing plan rather than getting their own (and since 2026-10-15, new ones go in as slots on an existing app, see the `chd-ds-demos` note above). Memory is the binding constraint — the plan routinely sits **>90%** memory, and a couple of apps leak to ~500 MB each (seen: `ds-aa-bgd-cyclone-monitoring`, `chd-ds-floodexposure-monitoring`).

**Symptom — deploy fails with 503 (`OneDeploy`/Kudu):** when the plan is memory-pegged, the Kudu/SCM site stops responding and `azure/webapps-deploy` fails with `Deployment Failed … Failed to deploy web package using OneDeploy to App Service. Service Unavailable (CODE: 503)` (often preceded by `Failed to set resource details: Failed to get app runtime OS`). This is **infra, not your code** — the build job is green and the same commit deploys fine once memory frees up.

**Fix / triage:**
1. Check plan memory: `az monitor metrics list --resource "$(az appservice plan show -n DsciAppServicePlan -g IMB-CHD-DataScience-EastUS2 --query id -o tsv)" --metric MemoryPercentage --interval PT5M --offset 30m -o table`. >85% ⇒ this is the cause.
2. Find the hogs: `MemoryWorkingSet` per app (`.../Microsoft.Web/sites/<app>`), then `az webapp restart -n <hog> -g IMB-CHD-DataScience-EastUS2` the top one or two to reclaim leaked memory. Wait ~2–3 min for metrics to reflect the drop, then re-run the failed deploy job (`gh run rerun <id> --failed`).
3. Restarting the *target* app's wedged slot alone is usually **not** enough if the plan as a whole is still pegged — free memory plan-wide first.
4. Durable fixes (team/RBAC decision, not a quick CLI): scale the plan **P0v3 → P1v3** (8 GB, ~2× cost) or stop low-value apps (`chd-demo`, `dev-testaccess`, `listmonk-demo`). See [SWA-RBAC constraint in mcp-connectors / storage notes]. This route was taken 2026-08-06: four apps stopped (`chd-ds-data-validation`, `chd-ds-demos`, `chd-ds-ipc-cerf`, `chd-ds-rosea-ipc` — see the note under the Azure table), though the three named above are still running.

**Distinct failure — container won't start after a green deploy (503 on the app URL, not the deploy):** check the container startup log, not the plan. Kudu VFS path `LogFiles/StartupLogs/{date}_{machine}_{success|failure}.log` (or `az webapp log tail … --slot <slot>`). A recurring cause here is a **stale BYOS blob mount**: e.g. the `chd-ds-floodexposure-monitoring` **`development`** slot mounts blob container `projects` on storage account `imb0chd0dev` at `/…/assets` (mount name `geo`); after the storage keys were rotated the mount fails with `VolumeMountFailure` / `App Service cannot access the storage account … reconfigure the mount`, and because the mount is **required** the container terminates → 503. Fix = re-set the mount's access key (`az webapp config storage-account update … --access-key <new>`). The **production** slot of this app has *no* mount and is unaffected — so prod can be 200 while dev is 503. Startup failures on this dev slot go back months (independent of any deploy).

## Azure Function Apps & Static Web Apps

Beyond App Service web apps, the same resource group now carries **Function Apps** and
**Static Web Apps (SWAs)** — the emerging pattern for client-side data apps is *SWA (static
build) + the shared [token issuer](token-issuer.md) (ephemeral scoped SAS) + blob (data
bytes)*, replacing always-on Python servers. Note: each SWA is its own Azure resource, so
creating one is an **IT request** (unlike deployments inside the shared `DsciAppServicePlan`)
— see [token-issuer.md](token-issuer.md#hosting-context--swas-and-the-it-resource-constraint).

| resource | type | repo | url | notes |
|---|---|---|---|---|
| chd-ds-token-issuer | Function App (Consumption, Linux, Py 3.11) | `ds-geospatial-impact-estimates` (`token-issuer/`) | https://chd-ds-token-issuer.azurewebsites.net/api/token | **shared multi-app** keyless SAS minter — [token-issuer.md](token-issuer.md) |
| chd-ds-satellite-impact-viewer | SWA (Free) | `ds-geospatial-impact-estimates` (`swa-deploy.yml`, branch `main`; was `v1` until 2026-12-02) | https://ashy-sea-03134990f.7.azurestaticapps.net | satellite impact viewer, current code; **development copy since 2026-12-02** (the public pages link the `chd-ds-geospatial-impact-viewer` App Service again); every environment reads the staging data tier since 2026-12-03 |
| dsci-monitor | SWA (Free) | `ds-pipelines-status` | https://thankful-ground-0e9f52a0f.7.azurestaticapps.net | pipelines-status dashboard (superseded by [pipeline-registry.md](pipeline-registry.md)) |
| CHD-HDXSignalsBlobTriggerApp | Function App (Linux) | — (HDX Signals) | — | blob-trigger function; not DS-team-owned day-to-day |

_Refresh:_ `az functionapp list -g IMB-CHD-DataScience-EastUS2 -o table` · `az staticwebapp list --query "[?resourceGroup=='IMB-CHD-DataScience-EastUS2']" -o table`

<!-- TODO: scripts/check_infra_drift.py only fingerprints `az webapp list` — Function Apps and
SWAs are invisible to the estate-drift axis; extend it to cover these two resource types. -->


## Databricks jobs → see the live registry

The per-job inventory + **live health** for the Databricks **and** GitHub-Actions prod pipelines is the generated **[pipeline-registry.md](pipeline-registry.md)** (`scripts/gen_pipeline_registry.py`) — one row per deployed job keyed by runtime handle, with last-success-vs-cadence health, the data-plane mode, and compute. That's the single source of truth (this section used to carry a hand table; it drifted). The compute platform (policies, clusters, the dev/prod model) is [databricks.md](databricks.md).

Snapshot of what the registry flags (2026-06-22): **7 down** — `Run ECMWF Storms` + `Run IBTrACS` + the `Cuba Hurricane Observational Monitor` failing every run; the intended-prod NHC GHA workflow (`ds-nhc-forecast`) failing since 8 Jun; `ds-afro-cholera`, `ds-acled-fetcher`, `ds-aa-mdg-monitoring` monitoring all silently stalled for weeks–months — plus the NHC/GDACS DAB jobs running `mode=dev` (cutover) and `Storm Alert` on a personal cluster. None of these were visible to `pipelines-status`. (Dev jobs are now health-monitored too.)

Update (2026-09-16): the `Run ECMWF Storms` / `Run IBTrACS` failures were fixed by **bundle-defined replacements** — `dbx:261276947757239` and `dbx:737451582204703`, both green and `data-mode=prod` — while the same-named, owner-locked UI jobs they replaced (`dbx:1053499360455948` / `dbx:638351145729392`) kept firing and failing daily until they were deleted — gone from the workspace by 2026-09-29, along with the paused legacy `Run NHC` `dbx:266763033249426` (infra-drift [#698](https://github.com/OCHA-DAP/ds-knowledge-base/issues/698)), so each name maps to one job again. Detail on [pipelines/storms-pipeline](../pipelines/storms-pipeline.md#jobs--schedule).

## GitHub Actions pipelines

Many pipelines run on **scheduled GitHub Actions** (cron in `.github/workflows/`), not Databricks — this layer was previously untracked here. The registry indexes them; per-workflow schedules + the full `jobs[]` list live on each pipeline page (one home per fact). Surfaced during systems ingestion 2026-06-17; growing as more pipeline repos are ingested.

| pipeline | repo | GHA workflows (summary) | page |
|---|---|---|---|
| floodexposure-monitoring | `ds-floodexposure-monitoring` | daily `23:15 UTC` exposure → chained `repository_dispatch` (raster-stats → quantiles) + keep-awake | [pipelines/floodexposure-monitoring](../pipelines/floodexposure-monitoring.md) |
| nhc-forecast | `ds-nhc-forecast` | `Run script` every 3h (GHA) — **disabled on GitHub since 2026-06-08**, so nothing writes its blob CSVs (last modified 2025-10-31); the paused Databricks `Run NHC` job `266763033249426` was deleted by 2026-09-29 ([#698](https://github.com/OCHA-DAP/ds-knowledge-base/issues/698)); the Databricks NHC writer is `ds-storms-pipeline`'s bundle `NHC Pipeline` | [pipelines/nhc-forecast](../pipelines/nhc-forecast.md) |
| imerg | `ds-imerg` | `run_download_imerg.yml` daily (+ Databricks `Run IMERG` `666239885322861`) | [pipelines/imerg](../pipelines/imerg.md) |
| hurricanes-monitoring | `ds-hurricanes-monitoring` | **superseded, all workflows disabled 2026-10-21**. It read the frozen `ds-nhc-forecast` CSVs and had sent no email since 2025-10-29; [Storm Alert](../pipelines/storms-alerts.md) on Databricks replaces it | [pipelines/hurricanes-monitoring](../pipelines/hurricanes-monitoring.md) |
| mdg-monitoring | `ds-aa-mdg-monitoring` | `run_monitor_imerg.yml` daily `16:00 UTC` (`Monitor IMERG`, live; + `keep-alive` ping job) — GHA-only, scheduled workflow on `main` | [pipelines/mdg-monitoring](../pipelines/mdg-monitoring.md) |
| eth-drought-monitoring | `ds-aa-eth-drought-monitoring` | `run_monitoring.yml` (`Ethiopia Drought Monitoring`) cron `0 6 6 2,4,5 *` — 6th at 06:00 UTC in Feb/Apr/May only, live; single `monitor` job, scheduled workflow on `main` (+ `workflow_dispatch`). Reads SEAS5 from **prod** DB but zone CSVs from the **dev** blob (`STAGE='dev'`) | [pipelines/eth-drought-monitoring](../pipelines/eth-drought-monitoring.md) |
| ken-drought-monitoring | `ds-aa-ken-drought-monitoring` | `run_monitoring.yml` (`Kenya Drought Monitoring`) — `workflow_dispatch`-only (no cron), live; GHA-only on `main` | [pipelines/ken-drought-monitoring](../pipelines/ken-drought-monitoring.md) |
| afro-cholera | `ds-afro-cholera` | `daily_alerts.yml` (`Daily Cholera Alert`) `0 6 * * *` + dispatch, live — Global Cholera Monitoring, Listmonk alerts (GHA-only) | [pipelines/afro-cholera](../pipelines/afro-cholera.md) |
| nga-flood-monitoring | `ds-nga-flood-monitoring` | `nga-gauge-monitor.yaml` daily `14:00 UTC` + dispatch, live (GHA-only) — Nigeria flood gauge monitor | [pipelines/nga-flood-monitoring](../pipelines/nga-flood-monitoring.md) |
| acled-fetcher | `ds-acled-fetcher` | `main.yml` daily `08:00 UTC` + `workflow_dispatch`, live (GHA-only on `main`) | [pipelines/acled-fetcher](../pipelines/acled-fetcher.md) |
| acled-conflict-index | `ds-acled-conflict-index` | `main.yml` weekly `0 9 * * 1` — **not firing** (workflow lives only on `feat/initial-scraper`, not the default branch; effectively `workflow_dispatch`-only); dev | [pipelines/acled-conflict-index](../pipelines/acled-conflict-index.md) |
| cholera-pdf-scraper | `ds-cholera-pdf-scraper` | 5 workflows: `download-latest-who-pdf.yml` `47 13 * * 2,5` → chained `extract-from-pdf` / `rule-based-extract` (`workflow_run`) → `post-process-extractions` (`workflow_call`), live; all `STAGE=dev` (dev blob) | [pipelines/cholera-pdf-scraper](../pipelines/cholera-pdf-scraper.md) |
| pipelines-status | `ds-pipelines-status` | Databricks job `Pipeline Status Refresh` `dbx:314917446421609` daily 06:00 UTC (fetch → dev blob) + `update.yml` `15 6 * * *` (download + commit, live); the `azure-static-web-apps-…0f.yml` SWA deploy was removed 2026-09-30 | [pipelines/pipelines-status](../pipelines/pipelines-status.md) |
| hti-hurricanes-impactmodel | `ds-aa-hti-hurricanes-impactmodel` | `main.yml` (2STG-XGB affected-population predictions) on push to `fede-implementation` + dispatch (daily cron commented out); runs off the feature branch (`main` stale) | [pipelines/hti-hurricanes-impactmodel](../pipelines/hti-hurricanes-impactmodel.md) |
| storm-impact-harmonisation | `ds-storm-impact-harmonisation` | `daily-gdacs-monitor-email.yml` `20 3,9,15,21 * * *` + `pdc-cyclone-poll.yml` `40 */3 * * *` + `deploy-app.yml` (Pages), all live off `main`; `usa-radii-exp_…(global-cyclones)` is now dispatch-only. The cerf-rr app-deploy was **retired 2026-08-03** (app ported to `ds-cerf-3rm-app`, slot deleted). All feature branches merged into `main` 2026-08-03 except `gdacs-adam-data`, kept unmerged by ADR 0004 | [pipelines/storm-impact-harmonisation](../pipelines/storm-impact-harmonisation.md) |
| slack-bot | `ds-slack-bot` | `dataset-updates.yaml` monthly `0 9 1 * *` (manual dataset-update Slack alerts) + `ci.yaml` — **not deployed** (lives on `manual-update-notifications`, unmerged) | [pipelines/slack-bot](../pipelines/slack-bot.md) |
| fji-storms-monitoring | `pa-aa-fji-storms` | `poll_fms_inbox.yml` every 10 min (the FMS email-relay watcher, live) → `run_monitor_forecast_trigger.yml` (`Check Trigger`, `repository_dispatch`, runs branch `initial-2025-trigger`, live); Databricks job `Fiji Cyclone Monitoring` `dbx:481931590521487` as a shadow since 2026-10-19; `keep_awake.yml` Mondays | [pipelines/fji-storms-monitoring](../pipelines/fji-storms-monitoring.md) |
| fms-tc-outlook | `ds-fms-tc-outlook` | `run_update_fms_outlook.yml` daily `05:00 UTC` (FMS 5-day TC outlook → Listmonk), cyclone season only (disabled by hand May–Oct); restarted 2026-11-05 in test mode (list 5); `keep_awake.yml` Mondays | [pipelines/fms-tc-outlook](../pipelines/fms-tc-outlook.md) |

_TODO: GitHub Actions has no single org-wide API like `az`/`databricks`; inventory grows as pipeline repos are ingested. Refresh per-repo via `gh workflow list -R ocha-dap/<repo>`._

## Netlify / Quarto Pub — rendered books outside GitHub

> **GitHub Pages sites are no longer listed here.** Every Pages site a DS repo serves, every product under it, and every other URL a page declares in `surfaces:` is swept, probed and auto-declared daily → **[pages-registry.md](pages-registry.md)** (D102). This table keeps only what no API can discover: books published from a laptop to **personal Netlify / Quarto Pub accounts**. Declare those too in the owning page's `surfaces:` (the registry probes them) — this table is the discovery-method note, not the inventory.

Books published from a laptop via `quarto publish` to a **personal Netlify / Quarto Pub account** are the one kind of rendered site no org API can discover, so they are listed here by hand. Declare each one in the owning framework / pipeline / analysis page's `surfaces:` as well (`kind: book`) — the registry probes it from there; this table exists so the *discovery method* (below) and the personal-account risk aren't forgotten, not as the inventory.

| site | repo | platform | kind | url | KB page |
|---|---|---|---|---|---|
| Afghanistan drought analysis book | `ds-aa-afg-drought` | Netlify (+ Quarto Pub mirror) | Quarto book | https://drought-aa-afghanistan.netlify.app | [frameworks/afg-drought/2026-04-04](../frameworks/afg-drought/2026-04-04.md) |
| Syria drought analysis book (2025, archived) | `ds-aa-syr-drought` | Netlify | Quarto book | https://book-aa-syria-drought.netlify.app | [analysis/syr-drought](../analysis/syr-drought.md) |
| Cuba hurricanes analysis book | `ds-aa-cub-hurricanes` | Netlify | Quarto book | https://ds-aa-cuba-hurricanes-analysis.netlify.app | [frameworks/cub-hurricanes/2026-06-17](../frameworks/cub-hurricanes/2026-06-17.md) |
| Global Flood Monitoring (GFM) book | `ds-flood-gfm` | Netlify | Quarto book | https://ds-global-flood-monitoring.netlify.app | [pipelines/flood-gfm](../pipelines/flood-gfm.md) |
| Cholera PDF-scraper (LLM extraction) book | `ds-cholera-pdf-scraper` | Netlify | Quarto book | https://llm-data-sraping.netlify.app | [pipelines/cholera-pdf-scraper](../pipelines/cholera-pdf-scraper.md) |

Notes:
- **Branch matters.** Several are served off a feature branch's `docs/` folder, not `main` — recorded in the platform column. The published site can lag (or lead) `main`.
- **Default Netlify/Pages URLs** (e.g. `psychic-adventure-…pages.github.io`) are auto-generated and fragile; prefer the named URL if the repo later sets one.

_Refresh (no single org-wide endpoint — iterate over repos):_
- GH Pages: automated — `python scripts/gen_pages_registry.py --apply` (daily in CI, `pages-registry.yml`).
- Netlify (best-effort; team uses personal Netlify accounts): `netlify sites:list` after `netlify login`, or grep repos for `netlify.toml`.
- **Best signal for Quarto books: `_publish.yml`** — `quarto publish` writes the exact target(s) + URL(s) into a `_publish.yml` next to `_quarto.yml`, even when there's no CI deploy workflow and no GH Pages. This is how the AFG book (Netlify + Quarto Pub, no deploy workflow) was found. Org-wide sweep: `gh search code --owner ocha-dap --filename _publish.yml --json repository,path`, then `gh api repos/ocha-dap/<repo>/contents/<path> --jq .content | base64 -d` for each. **Caveat:** `gh search code` only indexes **default branches of repos the token can read** — books published from a feature branch, or with `_publish.yml` gitignored, won't appear. This table is a floor, not a ceiling. (Last full sweep: 2026-06-25 → 5 books: afg, syr, cub, gfm, cholera-pdf-scraper.) These are often **personal** Netlify/Quarto-Pub accounts (AFG → `zackarno.quarto.pub`), so they won't show under any org inventory. Netlify auto-names can also carry typos (cholera → `llm-data-sraping`) — record the live address verbatim.
- Other per-repo hints: `_quarto.yml` / `_site/` / `docs/` output, a `.github/workflows/pages.yml`, or a README badge.
