---
content_type: method
last_reviewed: "2026-07-21"   # bump when a human verifies the page is still accurate
---

# Static data apps — pre-baked data on GH Pages or Azure SWA

Ship interactive data apps as **static JS + data**, instead of a Python server
(marimo/Streamlit/Dash on App Service). No runtime, no creds anywhere near the client, every
interaction instant (all client-side), and hosting is cheap or free. "Static data app" is not
one recipe, though — it's a choice on **two independent axes** that this page previously
conflated:

1. **Hosting platform** — **GitHub Pages** (free, public CDN, no Azure resource) or **Azure
   Static Web App** (SWA; Entra ID auth, PR previews — but IT-provisioned, see below).
2. **Where the data lives / how it reaches the browser** — baked into the build **artifact**,
   **committed to the repo**, **pre-rendered** into the output (no separate data store), or
   **fetched at runtime from blob** (via the [token issuer](../infrastructure/token-issuer.md)).

The axes are **genuinely independent**: the runtime-from-blob path in particular is *not*
SWA-only — the token issuer serves any client-side app, so **GitHub Pages + token-issuer +
blob** is a real option, better than baking data into the artifact when the data is
larger-than-JSON or fresher-than-deploy, whenever you don't need SWA's extra features (org-login
gating, PR previews, managed `/api/*` functions). Pick by data size, data sensitivity, and how
dynamic/fresh the visualisation has to be.

## When to use static at all

- The app reads **aggregate/tabular data** (admin-level stats, timeseries) that fits in tens of
  MB — not live rasters or per-request DB queries (unless you use a runtime-from-blob route
  below for larger-than-JSON data, on either GH Pages or SWA).
- The data is **non-sensitive** (GH Pages on a public repo is world-readable; SWA can gate).
- Freshness of "updated on a schedule" is acceptable (cron redeploys; hourly is fine in-season),
  **or** the analysis is a one-off snapshot (the pre-rendered route).

Stay on App Service when you need live DB queries, gated access, or heavy server-side
computation. (Python-in-the-browser via WASM/pyodide does **not** change the calculus: still
client-side, so still no secrets, no Postgres sockets, plus a 30–60 MB runtime.)

---

## GitHub Pages — four data modalities

All four publish to GitHub's free CDN, one Pages site per repo. They differ in **where the
data lives**, which is what drives the size / freshness / recommendation trade-off.

### a. Pages **artifact** storage — the recommended GH modality

Export the data at deploy time and ship it **inside the Pages artifact**, so it never enters
git. This is the reference pattern — `ds-storm-impact-harmonisation` (`app/`,
`export_app_data.py`, `.github/workflows/deploy-app.yml`), live at
<https://ocha-dap.github.io/ds-storm-impact-harmonisation/compare/> — see
[apps/storm-exposure-compare](../apps/storm-exposure-compare.md). Three pieces:

1. **Export script** (Python, runs in CI only): queries Postgres via `ocha-stratus`, does the
   joins once, writes JSON under `app/data/` (**gitignored** — data never enters git).
   Structure the output for lazy loading: one `core.json` loaded upfront (everything needed for
   the main interactions; keep it a few MB), plus per-entity files (`tracks/{iso3}.json`,
   `buffers/{storm}.json`) fetched on demand and cached client-side. Simplify geometries in
   PostGIS (`ST_SimplifyPreserveTopology` + `ST_AsGeoJSON(…, 2)`), and `dropna` key columns —
   `NaN` is invalid JSON.
2. **Static app**: plain `index.html` + `app.js` + `style.css`. Hand-rolled SVG charts (full
   control of axes/reflines; native `<input type=range>` gives live update-on-drag, which
   Streamlit sliders cannot do) and Leaflet from CDN for maps. Style per the team
   [style guide](style-guide.md) (HDX v2 design system).
3. **Deploy workflow** (GH Actions, Pages "workflow mode"): on schedule + `workflow_dispatch` +
   push-to-main touching `app/**`. Runs the export with **org-level `DSCI_AZ_DB_*` read
   secrets**, assembles the site, `actions/upload-pages-artifact` -> `actions/deploy-pages`.
   The artifact never touches git, deploys are atomic (a failed run leaves the old site up),
   and caching the export (`actions/cache`, key by run id + `restore-keys` prefix) makes
   app-only deploys ~20 s: refresh only on schedule, on opt-in dispatch input, or on cache miss.

Use this when the data is refreshed on a schedule and is more than "very light" — it's the
cleanest fit for a live-ish dashboard.

### b. Repo storage — light data only, **not recommended** otherwise

Commit the exported data file(s) **into the repo** alongside the app and let Pages serve them
directly (classic Pages "branch" mode, no export-in-CI step needed). Simplest to stand up, but
every refresh is a commit, the data bloats git history, and there's no atomic deploy. Reserve
for **very light, rarely-changing** data (a small lookup table, a handful of KB of JSON). For
anything that refreshes on a schedule or is more than trivially large, prefer the **artifact**
modality (a) instead — keeping data out of git is the whole reason that pattern exists.

Two lessons from the time this rule failed to bite (`ds-seas5-skill`'s ENSO slides, Sep 2026 —
~700 MB of per-country SVG/PDF renders committed, and *re-committed on every refresh*, before
being moved out):

- **"Data" includes rendered artifacts.** Generated images, SVGs, PDFs, and site bundles are
  data for this rule, even though they feel like "site assets" — the test is *bulky and
  regenerable from code + upstream data*, not the file extension. If a script produced it and
  a rebuild would replace it, it does not belong in git beyond trivial size.
- **Decide the storage mode BEFORE the first commit of generated output.** Git history keeps
  every version you ever committed — moving the files out later stops the growth but the old
  blobs are in the pack forever (rewriting a shared main is rarely worth it). The moment a
  product's generated output crosses a few MB, or refreshes on any schedule, set up the
  out-of-git path *first*.

When the deploy needs those artifacts, the working variant of modality (a) is a **blob-backed
bundle**: the render step uploads the files plus a sha256 bundle manifest to team blob
(derived outputs → dev stage), and the Pages deploy downloads and verifies them into the
artifact — durable (no actions/cache eviction), atomic, and the assembly asserts presence so
a failed download is a red deploy rather than a silently gutted site. Reference impl:
`ds-seas5-skill/pipeline/sync_enso_slides.py` + its `deploy-pages.yml` download step.

### c. Pre-rendered static site / book — **no separate data store**

When the visualisation **doesn't need to be dynamic or continuously refreshed**, skip the
data-export layer entirely: a GH Action renders a **Quarto/RMarkdown book, rendered docs site,
or a marimo notebook exported to WASM** at build time, with the data baked straight into the
rendered output. Nothing to store or fetch at runtime. This is the right call for a
point-in-time analysis write-up or an explorer over a fixed dataset. Many team sites already do
this on GH Pages (see the generated [pages registry](../infrastructure/pages-registry.md)):
the COD IDSR data-evaluation Quarto book, the `ds-teleconnections` docs/maps site, `ds-c3s-viz`,
and the marimo-WASM explorers (`ds-seas5-skill`, `ds-aa-ner-drought`, `ds-aa-vut-cyclones`).
(A pre-rendered book can equally be served from the shared App Service Plan when it needs
org-login gating — see the self-serve section; e.g. the `pa-aa-nga-cholera` book.)

#### Marimo authoring gotchas

Needed when **maintaining one of the existing marimo apps** (the WASM explorers above, or a
served one) — marimo is not a default for anything new (D93), so these are reference, not
guidance:

- Display a value with a **bare expression on the cell's last line** (`_fig`, not
  `return _fig`).
- **`_`-prefix cell-local variables**, or they leak into the notebook's global namespace and
  collide across cells.
- **`print()` is invisible in `marimo run`** — use `mo.md(...)` or `mo.ui.table(df)` to get
  anything in front of a reader.

### d. Runtime from blob via the token issuer — data lives outside the deploy

Host the static build on GH Pages exactly as in (a)/(b), but instead of shipping the data in
the artifact, **fetch it at runtime from blob storage** — the same
[token-issuer](../infrastructure/token-issuer.md) path the SWA route uses. The frontend calls
the shared **Azure Function App** (`chd-ds-token-issuer`) once on load; its managed identity
mints an ephemeral, scoped, read-only user-delegation SAS (keyless, ~24h, folder-scoped), and
the browser then reads PMTiles/Parquet/JSON **directly from blob** (browser→blob; the storage
account needs CORS for the `github.io` origin). No secret in the app, and `allowBlobPublicAccess`
stays `False`. The token issuer is **not SWA-specific** — it explicitly serves any client-side
app including GitHub Pages (see [token-issuer.md](../infrastructure/token-issuer.md#hosting-context--swas-and-the-it-resource-constraint)).

Reach for this when the data is **larger-than-JSON or needs to refresh independently of the
build** (so artifact storage (a) doesn't fit) **but you don't need SWA's extras** — org-login
gating, PR previews, or managed `/api/*` functions. It's the "something better than artifact
storage without standing up a SWA" middle ground: free public hosting on Pages + keyless
runtime blob reads. If you *do* need the whole site gated behind Entra logins or PR preview
environments, that's the SWA section below (only the hosting platform changes — the blob data
path is identical). Not yet used in a reference app; register the app in the issuer's allow-list
first (see token-issuer.md).

### GitHub Pages gotchas (all hit in the reference implementation)

- One Pages site per repo. If the repo already serves one (check
  `gh api repos/OCHA-DAP/<repo>/pages`), the new product **joins** it under the
  [landing-page convention below](#one-repo-one-pages-site--the-landing-page-convention) —
  never clobber the root.
- `quarto publish gh-pages` can't share a branch: it runs `git rm -r .` on the whole
  `gh-pages` branch before copying the book in (checked in Quarto 1.9.36), so on a
  branch-served site with a landing page it deletes every other product. Publish into a
  subdirectory instead: sync `_book/` into `book/` on a `gh-pages` worktree and refuse to push
  if anything outside `book/` changed (`ds-aa-lac-dry-corridor`
  `analysis/2026_cadc_drought_v3/publish_book.sh`).
- A frozen Quarto book can't take a prose edit for free. The freeze hash is the md5 of the whole
  `.qmd`, prose included, so under `freeze: auto` any text change re-executes that chapter.
  `freeze: true` reuses the old frozen markdown (the edit never shows), and rendering a single
  file always executes it. `ds-aa-cub-hurricanes` `book_cub_hurricanes/publish_book.sh` refuses
  to render while any chapter's freeze hash is stale; its ADR 0005 has the context.
- Switching Pages to workflow mode is a repo-settings change:
  `gh api -X PUT repos/…/pages -f build_type=workflow`.
- The `github-pages` **environment branch policy** may only allow old branches — add `main`
  (and any test branch) or deploys fail instantly.
- `workflow_dispatch`/`schedule` only register once the workflow is on the default branch;
  pre-merge testing needs a temporary `push:` trigger on the feature branch.
- Repo-level secrets **shadow** same-named org secrets — don't create empty repo ones.
- Leaflet basemaps: CARTO's `basemaps.cartocdn.com/light_all` tiles started rendering an
  "API KEY REQUIRED" watermark in September 2026. `ds-google-flood-hub` moved to Esri's
  key-free light-gray canvas
  (`server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`,
  note the `{z}/{y}/{x}` order, attribution "Tiles © Esri — Esri, HERE, Garmin, OpenStreetMap
  contributors"); `ds-seas5-skill` and `ds-storm-impact-harmonisation` still use the CARTO URL
  and need the same swap.
- World maps in **Equal Earth**: the UN General Assembly's "Correct the Map" resolution (4 Sept 2026,
  non-binding) encourages the Equal Earth projection over Mercator. Web-map tiles (Esri, CARTO, OSM) only come in
  Web Mercator, so an Equal Earth map is drawn from vector outlines with d3-geo (`d3.geoEqualEarth()`, SVG,
  `d3.zoom` for pan/zoom). Worked example and a reusable, simplified world outline file (FieldMaps admin 0,
  international worldview: disputed areas as on the UN Clear Map; USGS coastlines, public domain):
  `ds-heat-exposure` `site/app.js` (`initMap`) and `site/world.json` / `scripts/build_world.py`. Two gotchas:
  d3-geo is spherical, so a polygon ring wound counter-clockwise is drawn as the whole globe minus that
  shape: orient rings clockwise (shapely `orient(p, -1.0)`), and reverse any polygon whose `d3.geoArea` is
  over 2π after coordinate rounding. And d3-zoom multiplies wheel steps by 10 when ctrl is held, so
  if wheel zoom requires ctrl, set `.wheelDelta()` back to the plain step. FieldMaps notes that UN agencies
  should use the official layers on the UN Geospatial Hub where they can. Add the standard UN boundaries
  disclaimer under any map.
- Limits: 1 GB site, ~100 GB/month bandwidth (soft). Browser only downloads core.json + what's
  clicked, so published size ≠ per-visit transfer.
- Generated output (rendered images/SVGs/PDFs included) goes out of git BEFORE its first
  commit — history keeps every committed version forever, and "site assets" are not exempt
  from modality (b)'s size rule. See the repo-storage section above.

### One repo, one Pages site — the landing-page convention

(Above all of these sits the **[team hub](https://ocha-dap.github.io/ds-knowledge-base/)** — one generated page listing every repo's products; the per-repo
landing page is the door *into* a repo, the hub is how people find the door. D103.)

A repo gets exactly **one** Pages site, so everything it publishes shares one URL space. Both
failure modes have been hit for real: the second product clobbering the first (the gotcha
above), and a hand-maintained assemble step whose shared lines every later addition must also
edit — so contributions conflict, and a mistake silently overwrites someone else's product
(the motivation stated in `ds-storm-impact-harmonisation` PR
[#12](https://github.com/OCHA-DAP/ds-storm-impact-harmonisation/pull/12), where the convention
was introduced). The convention: **a landing page at the site root** — a card per product,
including *external* cards for things hosted elsewhere (a Netlify book, an Azure app) — with
each product under its own path. Styling is the HDX v2 tokens + particle hero + cards, so the
team's sites read as one system (template lineage `ds-geospatial-impact-estimates` →
`ds-seas5-skill`; the style knowledge itself is the HDX team's `hdx` plugin in
[`hdx-ai-hub`](https://github.com/OCHA-DAP/hdx-ai-hub), not this KB).

Two variants — pick by how the site will grow:

- **Manifest-driven (drop-in)** — products discovered by globbing `pages/products/*/page.toml`
  (title/blurb/`path`/order + a `[source]` of `local`/`repo`, or a bare `url` for an external
  card, `status = "deprecated"` for retired ones); a stdlib-only `pages/_build/assemble.py`
  validates and assembles, **failing loudly** on path collisions, missing keys, or traversal —
  a collision is a red CI run, not a silently overwritten page. There is no central list:
  adding a product touches no shared file, so parallel contributions merge cleanly (the
  `conf.d`-style drop-in idea). Choose this whenever more than one person adds pages
  independently, or the site is expected to accrete products. Reference:
  `ds-storm-impact-harmonisation/pages/` — its README's **"Reusing this in another repo"** is
  the lift recipe (copy `pages/_build/`, create `pages/products/`, add the assemble step to
  the Pages workflow; nothing in `assemble.py` is repo-specific). Rationale + history: PR #12
  and that repo's ADRs 0003/0004. One deliberate limit: manifests declare *data*, never
  commands to run — the deploy job holds DB credentials, so a product needing its own build
  step is a reviewed workflow edit, not a manifest entry.
- **Hand-edited cards** — same landing page, but `pages/index.html` cards are edited directly
  and the deploy workflow rsyncs fixed paths (`pages/` → root, `docs/` → `/app/`). Fine for a
  small site with one maintainer; every addition edits shared files, so it stops being fine
  exactly when contributions start overlapping. Reference: `ds-seas5-skill/pages/` (see
  [apps/seas5-skill](../apps/seas5-skill.md)).

**Link the site from the repo README.** Put a `**Site:** <landing URL>` line right under the
README's intro, plus a short "Pages site" section saying which branch serves it, where each
product comes from and how to publish (e.g. never `quarto publish gh-pages`). The README is
where people land first; a site it doesn't mention is found only through the hub. Reference:
`ds-aa-lac-dry-corridor` and `ds-aa-cub-hurricanes` READMEs.

Adopt the landing page **before** the second product exists if a second is at all plausible:
retrofitting moves the first product's URL — `ds-seas5-skill` had to move its app from `/` to
`/app/` and add hash/query forwarding on the landing page to keep saved links alive.

### Nested pages link back home (the one shared element)

Product pages under the landing page are deliberately **not** templated — a marimo export, a
Quarto book, and a hand-written HTML page all look different inside, and that's fine. The one
element every product page carries is a small **← back-to-home button at the top** linking to
the landing page, so a visitor who arrives deep in a product (shared link, search hit) never
dead-ends there.

Copy-paste snippet — self-contained on purpose, because nested products don't load the landing
page's stylesheet. Swap the colors for the landing page's own accent tokens (the values below
are `ds-seas5-skill`'s greens from `pages/assets/site.css`; the style authority stays the HDX
v2 system via the `hdx` plugin, not this snippet) and the label for the site's name — what
you're going back *to*, not "Home":

```html
<!-- back to the site landing page — first element inside <body> -->
<style>
  .home-link { display:inline-block; margin:10px 12px; padding:6px 12px;
    font:500 13px/1 'Roboto',system-ui,sans-serif; color:#1e795f;
    background:#e9f5f1; border:1px solid #d4eae4; border-radius:4px;
    text-decoration:none; }
  .home-link:hover { background:#d4eae4; }
</style>
<a class="home-link" href="../">← SEAS5 forecast skill</a>
```

- **`href` is relative, never `/`** — project sites live under `/<repo>/`, so `/` leaves the
  site entirely. `../` is right for a product's top-level page (one level deep); adjust for
  deeper pages.
- **How it gets in, per product type:** hand-written HTML → paste it. Generated exports
  (marimo, notebook exports) → inject it after the export step in the deploy workflow (a
  one-line insert after `<body>`). Quarto / mkdocs / Sphinx books → use the tool's own navbar
  config to add the link instead of the raw snippet.

---

## Azure Static Web App — when you need what Pages can't do

Reach for a **Static Web App** when you need something GitHub Pages structurally can't give you:
**Entra ID auth** (Standard tier gates the whole site behind org logins — Pages on public repos
can't), **PR preview environments**, or **managed `/api/*` functions** with DB creds
server-side. The static-app architecture is the same as the GH-Pages routes; what changes is the
hosting platform and the deploy target (`Azure/static-web-apps-deploy`, deployment token as a
GitHub secret — day-to-day CI publishing doesn't depend on anyone's Azure RBAC/PIM state).

**Note the runtime-from-blob data path is _not_ a reason to pick SWA over Pages** — it's the
same token-issuer pattern GH Pages modality (d) uses, so "I have larger-than-JSON data" alone
does *not* require a SWA. Choose SWA for the auth / preview / managed-function features; choose
GH Pages + token issuer if you only need the blob data path.

> **Status (2026-07-15):** the team's first purpose-built SWA is live —
> `chd-ds-satellite-impact-viewer` (satellite impact viewer, ADR-0023 in
> `ds-geospatial-impact-estimates`), Free tier, **PRs get preview environments** on a staging
> data tier. (`dsci-monitor`, the pipelines-status dashboard, was already an SWA but predates
> this page's pattern.) Reference-implementation apps still run on GitHub Pages.

**How the data reaches the browser — an Azure Function App handles the tokens** (identical to
GH Pages modality (d) above; the platform is the only difference). Team storage accounts have
`allowBlobPublicAccess=False`, so the data container is *not* public. Instead of baking a
long-lived SAS into config, the app calls the shared **[token issuer](../infrastructure/token-issuer.md)**
— an **Azure Function App** (`chd-ds-token-issuer`, Consumption/Linux/Py 3.11) whose managed
identity mints **ephemeral, scoped, read-only user-delegation SAS** tokens (keyless, ~24h,
folder-scoped). The frontend fetches a token once on load and reads PMTiles/Parquet/JSON
directly from blob (browser→blob; the storage account needs CORS for the app's origin). No
secret in the app. Reference: `chd-ds-satellite-impact-viewer`; see
[token-issuer.md](../infrastructure/token-issuer.md). (SWA also supports **managed functions**
`/api/*` with DB creds server-side — the hybrid for live/gated data, no CORS — if you need
server-side logic rather than just token-brokered blob reads.) Limits: 250 MB app (Free) /
500 MB (Standard) — that's the *app bundle*; the data lives in blob, not the bundle.

**The catch — we can't create SWAs ourselves yet (as of 2026-07).** Each SWA is its own Azure
resource, and the DS team's standing role (`Website Contributor`) **lacks
`Microsoft.Web/staticSites/write`** — `az staticwebapp create` returns `AuthorizationFailed`
(confirmed twice, incl. for the `adm.tdowning` account). The SWAs that *do* exist
(`chd-ds-satellite-impact-viewer`, `dsci-monitor`) were provisioned by someone with elevated
(Owner/User-Access-Administrator or PIM) access, not through a routine self-serve path — and
**no established IT process for getting a new one exists yet**. So treat a new SWA as
**currently blocked / an open ask with IT**, not a quick request. Until that access is sorted,
use the **[shared App Service Plan](#self-serve-alternative-deploy-into-the-shared-app-service-plan)**
(self-serve, no per-app resource) — see also
[token-issuer.md](../infrastructure/token-issuer.md#hosting-context--swas-and-the-it-resource-constraint).
Once a SWA resource *does* exist, day-to-day deploys are self-serve via its deployment token.

### Deploying to a SWA someone else created — gotchas (2026-12-02)

Hit while moving a provider-submission site onto a Standard SWA that IT had created from the
portal (reference: `cda-deploy.yml` in `ds-geospatial-impact-estimates`; the full dated log is in
the internal KB under `proposals/2026-10-unite-apps/`).

- **Read the app before writing a workflow:** `az rest` GET on the app, `properties.deploymentAuthPolicy`,
  `repositoryUrl`, `branch`, `customDomains`, `sku`. A portal-created app has policy **GitHub**:
  Azure then checks GitHub's ID token from the *linked* repo and the *generated* workflow
  filename, so a deploy from your own repo with your own workflow name fails with "No matching
  Static Web App was found or the api key was invalid" or "Could not determine the Static Web App
  from the GitHub OIDC workflow reference". Switch the policy to **DeploymentToken** first
  (`az staticwebapp disconnect`, then PATCH `deploymentAuthPolicy` with a `repositoryToken` and
  `buildProperties` incl. `skipGithubActionWorkflowGeneration: true`; recipe in the internal KB),
  and send the key only, no `github_id_token`.
- **Relinking or resetting regenerates the deployment key.** Re-read `az staticwebapp secrets list`
  and re-store the repo secret with `printf '%s' "$KEY" | gh secret set NAME` (no trailing
  newline) after any disconnect, `az staticwebapp update --source/--branch`, or policy change.
- **Secrets for managed Functions go in application settings** (`az staticwebapp appsettings set`,
  needs Contributor on the app). They are copied to PR preview environments, so previews need no
  separate handling. Never write secrets into the package.
- **A custom domain binds to the production environment only.** Previews stay on
  `<host>-<n>.<region>.<n>.azurestaticapps.net`. With the CNAME already in place,
  `az staticwebapp hostname set` validates in a couple of minutes.
- **Do not test managed Functions through a local deploy.** The action's container
  (`mcr.microsoft.com/appsvc/staticappsclient`) run under amd64 emulation on Apple Silicon
  uploads static sites fine but every Functions package it produced was refused ("Failed to
  deploy the Azure Functions"), including a one-function hello world; the same code from a GitHub
  runner deployed first time. A failure from that path says nothing about the app.
- **`skip_app_build: true` needs an `index.html` at the app location's root**, or the client
  stops with "Failed to find a default file". A route rewrite of `/` can still serve another page.
- **Pin `platform.apiRuntime`** in `staticwebapp.config.json` (Node 20 worked on a Standard app
  in December 2026); do not rely on the default.

---

## Self-serve alternative: deploy into the shared App Service Plan

When you don't want to wait on an IT request, the **App Service Plan is a single,
already-blessed resource** that the team's apps share. Plans in RG
`IMB-CHD-DataScience-EastUS2`: **`DsciAppServicePlan`** (P0v3 Linux, prod) /
**`DsciAppServicePlan-Dev`** (B2).

**Since 2026-10-15 we can't create new web apps either — use a deployment slot.** The cloud
admins replaced the team's resource-group-level `Website Contributor` with resource-group
**Reader** plus `Website Contributor` on each *existing* web app. So `az webapp create` now fails
with `AuthorizationFailed` on `Microsoft.Web/sites/write` (tested 2026-11-17). What still works
is adding a **slot** to an existing app you hold `Website Contributor` on: a slot gets its own
URL, runtime, startup command, settings and deploy credentials, and runs on the parent's plan.
**`chd-ds-demos`** is the app the team uses for this: the app itself has been stopped since
2026-08-06, but its slots run independently (`bulletin`, `bulletin-dev`, `rainy-season`,
`cirv`). Slots need a Standard-or-higher plan, so they work on `DsciAppServicePlan` (P0v3) but
not on `DsciAppServicePlan-Dev` (B2).

Recipe for a **Python app in a new slot** (set up 2026-11-17 for the [CIRV app](../apps/cirv-app.md),
Streamlit; deployed and running since 2026-11-24, so the build and startup steps below work):

```bash
RG=IMB-CHD-DataScience-EastUS2; SLOT=<name>
# No --configuration-source: cloning would copy the parent's app settings (and any secrets).
az webapp deployment slot create -n chd-ds-demos -g $RG --slot $SLOT
az webapp config set -n chd-ds-demos -g $RG --slot $SLOT --linux-fx-version "PYTHON|3.14" \
  --web-sockets-enabled true \
  --startup-file "python -m streamlit run app.py --server.port 8000 --server.address 0.0.0.0 --server.headless true"
az webapp config appsettings set -n chd-ds-demos -g $RG --slot $SLOT --settings SCM_DO_BUILD_DURING_DEPLOYMENT=true
az webapp log config -n chd-ds-demos -g $RG --slot $SLOT --docker-container-logging filesystem
```

WebSockets are needed for Streamlit (and marimo). `SCM_DO_BUILD_DURING_DEPLOYMENT=true` makes
the deploy install `requirements.txt`. The URL is
`https://chd-ds-demos-<slot>-<hash>.eastus2-01.azurewebsites.net` (`az webapp show --slot` gives it).

**Letting someone deploy without an Azure login:** store the slot's **publish profile** as a
repo secret and deploy with `azure/webapps-deploy@v3` (`app-name: chd-ds-demos`,
`slot-name: <slot>`, `publish-profile: ${{ secrets.… }}`). The profile gives full access to that
one slot (files, deploys and its app settings) and nothing else, so anyone who can push to the
repo can read any key put in the slot's settings. Two catches:

- A publish profile only works once **SCM basic auth** is on for the slot. It was off on the
  `cirv` slot when created. Turn it on for SCM only, leaving FTP off:
  `az rest --method put --url "https://management.azure.com/<slot resource id>/basicPublishingCredentialsPolicies/scm?api-version=2023-12-01" --body '{"properties":{"allow":true}}'`.
- Claude Code's safety check blocks piping the profile into a secret, so run it yourself:
  `az webapp deployment list-publishing-profiles -n chd-ds-demos -g $RG --slot $SLOT --xml | gh secret set AZURE_WEBAPP_PUBLISH_PROFILE -R OCHA-DAP/<repo>`.

Reference workflow (manual-dispatch only, checks `requirements.txt` first):
`ds-cirv-automation/.github/workflows/deploy-azure.yml`. Build log:
`az webapp log deployment show -n chd-ds-demos -g $RG --slot $SLOT`.

The recipe below creates a **new web app** on the plan. It is how the `pa-aa-nga-cholera`
cholera book was set up before 2026-10-15 and no longer works for team accounts. It is kept for
the static-site settings (`pm2 serve`), which apply to a slot too. Recipe for a **static site**
(e.g. a rendered Quarto book):

```bash
RG=IMB-CHD-DataScience-EastUS2; APP=chd-<repo>
az webapp create -n $APP -g $RG -p DsciAppServicePlan --runtime "NODE:22-lts"
az webapp config appsettings set -n $APP -g $RG --settings SCM_DO_BUILD_DURING_DEPLOYMENT=false
az webapp config set -n $APP -g $RG --startup-file "pm2 serve /home/site/wwwroot --no-daemon --spa"
# deploy a zip of the built site's CONTENTS (index.html at the zip root -> wwwroot)
az webapp deploy -n $APP -g $RG --type zip --src-path site.zip
```

Repeat deploys via GitHub Actions `azure/webapps-deploy@v3` with the web app's **publish
profile** as a repo secret (no resource creation, no deployment token) — reference workflow
`ds-geospatial-impact-estimates/.github/workflows/azure-deploy.yml` (builds once → staging slot
→ reviewer-gated production slot). For a **dynamic app** (marimo/Dash/FastAPI) the same plan
hosts it with a gunicorn/uvicorn startup command.

**Making it org-login-internal — Entra Easy Auth** gates the App Service site to UN-tenant
logins, but it needs an Entra **app registration**, which requires identity-object creation
rights *not* in `Website Contributor`. Easiest path is the Portal Express flow (auto-creates the
registration under your identity): web app → **Authentication** → **Add identity provider** →
**Microsoft** → *Create new app registration*, **single tenant**, **Require authentication**.
Until that's on, the site is public; a client-side password prompt (obfuscation, not real auth)
is the only self-serve interim gate. For a Python app (Streamlit and similar) the prompt can run
on the server instead, so nothing is sent before the password: see the
[CIRV app](../apps/cirv-app.md)'s `password_gate.py` (team password, a hash in the repo,
30-day remember-me cookie). It hides only the hosted page: in a public repo the code and input
files stay readable.

> **First worked example (self-serve route):** `pa-aa-nga-cholera` cholera analysis book —
> `chd-pa-aa-nga-cholera` on `DsciAppServicePlan`, static `_book` via `pm2 serve`.

## After publishing — where the URL is recorded

Declare every published URL on the owning KB page's `surfaces:` (`{url, kind, title}`, D102) — or let the daily
`gen_pages_registry.py` sweep find it and append an `auto: true` entry you then give a `kind`. The generated
[`infrastructure/pages-registry.md`](../infrastructure/pages-registry.md) is the live inventory (HTTP status, title,
products found under each landing page vs declared). Netlify / Quarto Pub sites can't be swept — declare those by hand.
Every surface the registry knows is then a card on the **[team hub](https://ocha-dap.github.io/ds-knowledge-base/)** (D103) — the landing page above all the
per-repo landing pages, served at the KB's own Pages root with weekly thumbnails. Its cards are generated from the
declaring page's `surfaces[].title`/`kind` and `purpose`/`summary`, so that is where a mislabelled card gets fixed.

## Comment rounds: a review copy on Claude artifacts

When colleagues need to comment on a published site in place (select a sentence, leave a note),
give them a **review copy** as a Claude artifact. The Pages site stays the record; the copy is a
place to comment, made from the same deploy, and replaced after each round of comments (D129).
First used on the Google flood benchmark site (`ds-google-ai-climate-benchmarking`), December 2026.
Reviewers need a Claude login in the same claude.ai organisation; for anyone else, use PDF
annotations or a GitHub issue.

**Rules, which keep the copy from drifting from the site:**

1. **The copy is the deploy, byte for byte.** Publish the files the Pages deploy served for the live
   commit. Not a local build: one built before its commit carries the previous commit's stamp. And
   never a page Claude writes or retypes.
2. **Nobody edits the copy.** Comments become changes in the repo, the site redeploys, and the copy
   is replaced. No `edit_version`, and no fixes accepted in a comment thread (see the limits below).
3. **One copy per site, replaced whole.** Republish to the same artifact with `mode: "replace"`,
   labelled with the short commit. Record the artifact's slug where later sessions will find it (the
   repo's `CLAUDE.md` or a memory note), so nobody makes a second copy.
4. **Check it, don't trust it.** `list_files` returns each served file's sha256: compare them with
   the deploy files, and those with the live site.
5. **One round per commit.** Share one commit, work through its comments, then replace the copy once.

**Steps, in a Claude Code session with the claude-artifacts connector:**

```bash
# the push run that deployed the live commit, and its Pages files
gh run list --workflow "<pages workflow>" --event push --limit 3
gh run download <run-id> -n github-pages -D review-dl
mkdir review-copy && tar -xf review-dl/artifact.tar -C review-copy
# the deploy is what the site serves: the two hashes match
curl -s "https://ocha-dap.github.io/<repo>/<page>/?cb=$(date +%s)" | shasum -a 256
shasum -a 256 review-copy/<page>/index.html
```

Then Claude publishes every file except `.nojekyll` with `publish_files`: `as` is the path under
the site root, `index.html` first, the title is the landing page's own `<title>` (so the server has no
reason to touch it), and the label is the short commit. The artifact starts private. Claude runs
`list_files` and compares hashes, and the owner shares it from claude.ai as a **commenter**, since an
editor can change the copy. To collect feedback, ask Claude to run `read_comments` on the slug: each
comment comes back with its file (`benchmark/index.html`), a CSS path to the paragraph, and the
words selected. Copy what changed, and why, into the PR, because the comments stay on claude.ai and
not in git.

**Limits, from the first use:**

- **Links between pages work; downloads do not.** Relative links (`benchmark/`, `../data/`) open
  inside the copy, and links to other sites open outside it. A link to a CSV or another file the
  browser would download does nothing, because the artifact's frame blocks downloads. Send
  reviewers to the live site for data files, or link tables to their GitHub file at the build commit.
- **A comment sent to Claude is answered by a Claude on claude.ai, not by the session that holds the
  repo.** It can read the page but not the repo. In the first test it replied within seconds and
  offered to fix a "typo" that was a half-selected word. Fine for "what does this mean", never for
  fixes.
- **Not automatic.** Only Claude can publish to an artifact, so CI cannot update the copy. And a copy
  that shows the live site is not possible, because artifacts block fetches and iframes to other sites.
- **Untested so far:** whether a viewer stays on the version first shared with them until the owner
  moves the share forward (the artifact docs suggest so), and whether comments stay attached when
  the copy is replaced. Both are reasons to replace it once per round.
