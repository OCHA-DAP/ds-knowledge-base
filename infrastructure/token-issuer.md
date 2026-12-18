---
content_type: infrastructure
last_reviewed: "2026-07-16"   # bump when a human verifies the page is still accurate
source_repo: ocha-dap/ds-token-issuer
code_ref:
  - function_app.py
  - allowlist.json
  - allowlist.py
  - scripts/deploy.sh
  - .github/workflows/deploy.yml
  - README.md
  - docs/adding-an-app.md
  - docs/deploy.md
  - docs/decisions/0001-keyless-sas-token-issuer.md
---

# chd-ds-token-issuer — shared keyless SAS token issuer

> The canonical reference is the spoke: the README, `docs/` and decision records of
> [`OCHA-DAP/ds-token-issuer`](https://github.com/OCHA-DAP/ds-token-issuer) (see `code_ref`).
> This page is the KB summary — trust the spoke where they diverge.
>
> **Moved 2026-12-17.** The code lived in `token-issuer/` of `ds-geospatial-impact-estimates`
> until then (ADR-0022 there, now ADR-0001 in the new repo). The Function App, its address
> and its response did not change. `deploy.sh`, `deploy-zip.sh` and `config-zip` are all
> retired. A merge to `main` of the new repo deploys by itself (its Deploy workflow runs
> `scripts/deploy.sh`); running that script by hand is the fallback. There is no other route.

A **shared, team-wide** Azure Function App that mints **ephemeral, scoped, read-only SAS
tokens** for our web apps — so a browser can read data (PMTiles, Parquet, …) **directly from
blob storage** with **no long-lived secret stored anywhere** (no account key, no hand-rotated
SAS in app settings). Built for the satellite impact viewer (Venezuela earthquake response)
but deliberately **multi-app**: registering a new app is one allow-list entry, added by pull
request to `OCHA-DAP/ds-token-issuer`. Use it for any client-side-blob app instead of baking a SAS
into config.

- **Endpoint:** `GET https://chd-ds-token-issuer.azurewebsites.net/api/token?app=<id>&tier=<staging|prod>`
- **Resource:** Function App `chd-ds-token-issuer` (Consumption plan, Linux, Python 3.11),
  RG `IMB-CHD-DataScience-EastUS2` (OCHA-PROD). Runtime storage `chd0tokenissuer` (bookkeeping
  only, no project data). Effectively **free** at our traffic (Consumption; ~one call per
  page-load, not per tile; free up to ~1M hits/month).

## How it works

The Function's **system-assigned managed identity** (principal
`ab58f738-0a28-4b2c-a69f-96800e6630d8`) calls `getUserDelegationKey` and mints a
**user-delegation SAS** — keyless (never touches the account key), **read-only**,
**directory-scoped**, **~24h expiry**. An **allow-list** (the file `allowlist.json` in the
`ds-token-issuer` repo, checked by `allowlist.py` when the service starts; a list that breaks
a rule stops the service from starting) maps each `?app=` id to a storage account + folder, and each
`?tier=` to a directory (e.g. the viewer's `platinum` staging vs `platinum-prod` data split);
unknown `app`/`tier` → HTTP 400. So there is **no arbitrary-path minting** — you can only get
a token for a folder someone deliberately registered.

Response JSON gives the frontend everything it needs:
`{account, container, base_url, platinum_dir, sas, mode, expires}` — `mode:
"delegation-platinum"` means keyless user-delegation (the intended path); a `scoped-*` mode
would indicate a fallback. Frontend pattern: fetch once on load, keep in memory, build URLs as
`` `${base_url}/${dir}/…?${sas}` ``, re-fetch before expiry. All actual data bytes go
browser→blob directly; the storage account needs **CORS** for the app's origin.

## Registering a new app

Follow [`docs/adding-an-app.md`](https://github.com/OCHA-DAP/ds-token-issuer/blob/main/docs/adding-an-app.md)
in the issuer's repo. In short:

1. **Check the folder is public and exists.** The endpoint is anonymous, so an allow-list
   entry publishes everything in its folder, including what a pipeline writes there later.
2. **Open a pull request** to `OCHA-DAP/ds-token-issuer` adding the entry to
   `allowlist.json`. A code owner must approve it; that approval is the security control.
3. **Merge.** The repo's Deploy workflow then runs `scripts/deploy.sh`, which checks every
   registered app against the live service and puts the previous version back by itself if
   a check fails. Watch the run: a red Deploy run means the new entry is not live.
   **Fallback:** run `scripts/deploy.sh` by hand
   ([`docs/deploy.md`](https://github.com/OCHA-DAP/ds-token-issuer/blob/main/docs/deploy.md)).
   That needs **Website Contributor on the Function App** (`chd-ds-token-issuer`), which the
   team's ADM accounts hold since 2026-12-17.
4. **Another storage account** needs IT first: the issuer's identity must hold
   **`Storage Blob Data Reader` at account scope** there (required for
   `getUserDelegationKey`). Currently granted on `imb0chd0dev` only. Gotcha: management-plane
   "Reader" is **not** "Storage Blob Data Reader".

**History worth knowing, because it cost weeks.** Three deploy routes were written to avoid
asking IT for a role, and each broke: `deploy.sh` (needed `listKeys`, held for one week in
July 2026); `az functionapp deployment source config-zip` (on 2026-09-25, az CLI 2.77.0
stored the zip's *path string* as the package and every registered app answered 503 for
about an hour — **never use it on this app**); `deploy-zip.sh` (dead from 2026-10-15, when
the team's Website Contributor moved from the resource group to individual apps and both
Function Apps were left out). Between 2026-10-15 and 2026-12-17 **no team account could
deploy the issuer**. If a deploy fails with `AuthorizationFailed`, check the role assignments
on the Function App first; do not look for another route.

## Security model

The endpoint is **anonymous by design**: the SAS it hands out is read-only, folder-scoped, and
short-lived — it grants nothing a normal visitor to the app couldn't already read, and it is
not the account key (can't write, delete, or reach other folders). The other half of the
model: the issuer's identity can read **all of `imb0chd0dev`**, so the allow-list is what
keeps the rest of the account private. One approved entry makes its folder public; that is
why every change to the issuer's repo needs a code owner's approval. **If an app serves
sensitive data**, gate the endpoint (API key / allowed-origins / Entra sign-in) *before*
registering it — or isolate that data in a storage account the issuer's MI has no grant on.

## Consumers

| app | how it uses the issuer |
|---|---|
| Satellite impact viewer — **SWA** `chd-ds-satellite-impact-viewer` (supersedes the App Service version) | browser calls the issuer **directly** (`VITE_TOKEN_URL` build-time config → issuer endpoint incl. `app`/`tier`); data read client-side (PMTiles/hyparquet) per ADR-0011/0023 |
| Satellite impact viewer — App Service `chd-ds-geospatial-impact-viewer` (classic URL / fallback) | **indirect**: browser calls same-origin `/api/token`; the FastAPI route proxies the issuer server-side (cached, refreshed when <6h left) with a graceful fallback chain — issuer → own-MI-minted delegation SAS → legacy `GIE_PLATINUM_SAS` app setting → `mode: unavailable` (`api/main.py`) |
| Regional seasonal forecasts gallery — **GitHub Pages** `ocha-dap.github.io/ds-regional-forecasts` | browser calls the issuer directly on load (`app=regional-forecasts`, tiers `assets` = derived thumbnails/maps, `raw` = original PDFs/shapefiles); falls back to repo-relative paths if unreachable. First GH-Pages consumer — proves the issuer works beyond Azure-hosted apps |
| Flood labels viewer (CEMS + UNOSAT) — GitHub Pages `pages/flood-labels/` in `ds-geospatial-impact-estimates` | `?app=flood-labels&tier=platinum` → read-only on `global/flood_labels/platinum` (the combined Portolan catalog); page reads PMTiles + index client-side; registered 2026-09-25 |
| CEMS flood labels viewer (the earlier, CEMS-only page) — GitHub Pages in `ds-geospatial-impact-estimates` | `?app=cems-flood-labels&tier=platinum` → read-only on `global/copernicus_ems/flood/platinum`; kept until the combined page is confirmed |

(Add a row when you register an app. The live list of app and tier names is `allowlist.json` in
the issuer's repo.) See [apps/chd-ds-geospatial-impact-viewer.md](../apps/chd-ds-geospatial-impact-viewer.md)
and [deployments.md](deployments.md#azure-function-apps--static-web-apps).

## Hosting context — SWAs and the IT resource constraint

The issuer pairs naturally with **Azure Static Web Apps** as the team's emerging pattern for
client-side data apps: SWA (Free tier) hosts the static build, the issuer vends tokens, blob
serves the bytes — no always-on server. SWAs also support Entra ID password-protection if ever
needed. **But note the issuer is not SWA-specific** — it serves any client-side-blob app
(App Service, GitHub Pages, or SWA); the App Service viewer consumes it too (see Consumers).

**The catch — the DS team can't create SWAs yet (as of 2026-07).** Each SWA is its own Azure
resource, and our standing `Website Contributor` role **lacks `Microsoft.Web/staticSites/write`**
(`az staticwebapp create` → `AuthorizationFailed`). The existing team SWAs were stood up via
elevated (Owner/UAA or PIM) access; there is **no routine self-serve or established IT path for
a new one yet**, so treat a new SWA as currently blocked. The shared `DsciAppServicePlan` App
Service Plan is the **self-serve** alternative: the *plan* is the resource, so we can create
deployments inside it without a per-app resource request — see
[static-data-apps.md](../methods/static-data-apps.md#self-serve-alternative-deploy-into-the-shared-app-service-plan).
Free-tier SWAs deploy via a **deployment token** (GitHub secret), so day-to-day CI publishing
doesn't depend on anyone's Azure RBAC/PIM state once the resource exists.
