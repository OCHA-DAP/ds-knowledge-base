---
content_type: infrastructure
last_reviewed: "2026-11-23"   # bump when a human verifies the page is still accurate
---

# The team site on datascience.unocha.org

> **Proposed (D126), for the team to review.** Built so far: the main app, which has served the AA tracker at `datascience.unocha.org/aa-tracker/` since 30 November 2026 (every other address redirects to www.unocha.org for now), and placeholders for two signed-in test copies (see [Staging](#staging)). There is no Front Door yet. Every site stays on GitHub Pages (`ocha-dap.github.io/<repo>/`) by default: it is free and fine for most sites. A site moves to `datascience.unocha.org` only when the team decides, one site at a time, for example when it needs more reliable availability or access than GitHub Pages gives. The damage analysis platform, which the team is building, would start there as a product.

How each site is built stays in [static-data-apps.md](../methods/static-data-apps.md).

![The parts of datascience.unocha.org: Azure Front Door sends each hostname and path to the main app, an app of its own, the API app or a signed-in app (the staff app at internal., a product for one group, a test copy); every site that has not moved stays on GitHub Pages](datascience-site.svg)

Front Door would hold the name and its certificate, as the only route to every app (when it is set up is an [open question](#open-questions-for-the-team); today the name points straight at the main app); OCHA's IT team (TSS) keeps the DNS records in the `unocha.org` zone. Static Web Apps use the Standard plan. Dashed lines are not settled: no signed-in app is live yet, and the `api.` route depends on a test. Diagram source: [datascience-site.d2](datascience-site.d2).

## Addresses

| Address | What is there | App |
|---|---|---|
| `datascience.unocha.org/` | The landing page: lists the sites the team chooses, wherever they are | main, `chd-ds-web-main` |
| `/analyses/` | The list of analyses, by topic | main |
| `/analyses/<slug>/` | An analysis that moved. `<slug>` is the repo name without `ds-` | main; its own app if over 100 MB |
| `/<name>/` | A public product that moved or started there: a stand-alone site the team keeps up to date for people outside the team, named by hand | main, copied in by the assembly job (the AA tracker); or its own, `chd-ds-web-<name>` |
| `internal.datascience.unocha.org/<name>/` | Pages for any UN account except guest accounts; `/<name>/admin/` for named people. Every path requires sign-in | the staff app, `chd-ds-web-internal` |
| `<name>.internal.datascience.unocha.org` | A staff product or server app that needs an app of its own | its own, `chd-ds-web-<name>-internal` |
| `<name>.datascience.unocha.org` | A product for one group of people (`ait-viewers.datascience.unocha.org`) | its own, `chd-ds-web-<name>` |
| `<name>-test.datascience.unocha.org` | A product's test copy, which always requires sign-in | its own, `chd-ds-web-<name>-test` |
| `api.datascience.unocha.org/<name>/mcp` and `/<name>/v1/…` | Public MCP servers and APIs | App Service |
| `ocha-dap.github.io/<repo>/` | Every other site | GitHub Pages |

| On GitHub Pages | On datascience.unocha.org |
|---|---|
| `ocha-dap.github.io/ds-aa-tracking/` | `datascience.unocha.org/aa-tracker/` (moved 30 November 2026) |
| `ocha-dap.github.io/ds-seas5-skill/app/` | `datascience.unocha.org/seas5-alerts/app/` (as a product) |
| `ocha-dap.github.io/ds-aa-ner-drought/app/` | `datascience.unocha.org/analyses/aa-ner-drought/app/` |

- Everything a repo publishes keeps its place under its address ([landing-page convention](../methods/static-data-apps.md#one-repo-one-pages-site--the-landing-page-convention)). Topics are labels on the landing page and the address has no topic in it, so an analysis can change topic and keep its address.
- An analysis is not republished on a daily or weekly schedule (monthly is fine), because every deploy replaces the whole main app. The AA tracker, a product, is the exception today: the assembly job copies it every 30 minutes. Scheduled sites are an open question.
- Reserved at the root: `analyses`, `apps`, `api`, `mcp`, the product names and the landing page's own folders (such as `assets`). A Static Web App also sends `/api` to its own API backend. The list of what is on the site should refuse a name that takes one, or a duplicate (to add).

## Which sites move

The AA tracker moved first, on 30 November 2026, into the main app; its GitHub Pages address forwards. The team could archive analyses it no longer maintains.

Where each of the 49 public Pages sites of 20 November 2026 would go if the team moved it (the AA tracker has since moved; the [full table](#every-repo-and-where-it-would-go) is at the end):

- 4 products: the AA tracker and three guesses (SEAS5 precipitation alerts, geospatial impact estimates, storm alerts sign-up). Names are placeholders.
- 23 analyses.
- 20 that stay on GitHub Pages: 9 republished on a schedule (an open question), 5 team tools and documentation (as does work in progress), 6 behind passwords (until sign-in exists).
- 2 that could switch Pages off: the superseded pipeline status page, and `ocha-lens` (Pages serves a package's branch there).

## Apps and cost

- **Main app**, from the repo `OCHA-DAP/ds-web-main`. Its assembly job runs every 30 minutes. Today it copies the AA tracker from its GitHub Pages address (only the files the tracker lists as open, with their checksums, in `open-site-files.json`) and deploys when something changed. If the tracker's copy can't be read or doesn't match its list, the job uses the copy already live; if the whole would pass 400 MB or 10,000 files (below the plan's limits), it deploys nothing. Later it would also add the landing page, the list of analyses and each analysis that moves.
- **An app of its own** is published by its own repo's workflow. An analysis that moves to one keeps its `/analyses/` address, because Front Door uses the most specific matching route, ahead of the main app's catch-all. Any analysis can make that move later (for example if the main app passes about 400 MB).
- **Limits per app** (Standard plan, [quotas](https://learn.microsoft.com/en-us/azure/static-web-apps/quotas)): 500 MB published, 2 GB including preview copies, 15,000 files. Every site gets measured before it moves.
- **Price** ([pricing](https://azure.microsoft.com/en-us/pricing/details/app-service/static/)): USD 9 per app per month, whatever its size, and USD 35 a month for Front Door Standard. Traffic: 100 GB a month included per subscription, then USD 0.20 per GB, plus Front Door's traffic charges. Today, with no Front Door, the main app and the two test copies cost USD 9 a month each. With Front Door, about USD 44 a month for the main app and Front Door; the AA tracker adds nothing, since it is in the main app. The staff app, each app of its own and each test copy add USD 9 a month. Most of what a move costs is work: forwarding pages, address checks and password paths (below).
- **Settings on every app.** Front Door passes the path through unchanged, so each app keeps its files under its path (`aa-tracker/`, `analyses/<slug>/`). Once the landing page exists, the main app answers every other address with its 404 page; today it redirects them to www.unocha.org. `trailingSlash` is `auto`, so `/aa-tracker` redirects to `/aa-tracker/` as on GitHub Pages; it also drops `.html` from addresses with a redirect, which the AA tracker's page-view counter must allow for. Each app lists the hostname it is served on as an allowed forwarded host, so redirects and sign-in use the public name. Public apps switch off the built-in sign-in addresses (`/.auth/login/…`). Front Door caching stays off at first; if it is turned on later, each deploy purges its path.

## Moving a site

- **Forwarding pages.** GitHub Pages can't send a real redirect. A site that moves to an app of its own replaces each old page on GitHub Pages with a small page that sends the reader to the new address. A site copied into the main app keeps its full pages on GitHub Pages, since the assembly job copies from there, and each page forwards browsers to the new address with a script (the AA tracker). Either way the old addresses keep working permanently: sent alert emails and endorsed framework documents use them.
- **Data files that programs read** (JSON, CSV, `llms.txt`) also stay at the old address, for a transition period or for as long as the assembly job copies the site from there, because a forwarding page breaks a program that expects data. The KB's AA tools take the tracker's address from `KB_AA_TRACKER_BASE`, and the KB's generators that name a moved repo's old address are updated in the same change. Links inside a site to its own full `ocha-dap.github.io` address change to the new one.
- **Services that check the address.** The AA tracker's page-view counter and its proxy accepted only `ocha-dap.github.io` until its move, and were changed with it: otherwise counts drop to zero with no error. Its `llms.txt` writes the address set in `SITE_URL`. The token issuer's allowed callers and the storage's CORS setting name the regional forecasts site and the geospatial impact estimates flood-labels page ([token-issuer.md](token-issuer.md)). GitHub Pages sends `access-control-allow-origin: *` on every file; a Static Web App does so only if configured to.
- **Password pages** stay on GitHub Pages until Entra ID sign-in exists. Six repos stay on GitHub Pages entirely: three password sites, and three with nothing open apart from a landing page. At least six product and analysis repos mix open and password pages. Such a repo lists its password paths before it moves: its deploy (or the assembly job) leaves them out, the forwarding pages skip them, and moved pages link to them by their full old address. The table at the end misses some, so the repo's own list is the reference.

## Signed-in sites

Proposed. No signed-in app is live yet. Only one app on a hostname can use the built-in sign-in of Static Web Apps or App Service: it runs at `/.auth/` on the root of the host, with one sign-in cookie per host, and Front Door does not sign people in. So the hostname sets who can open a page: `datascience.unocha.org` is public, `internal.` is for any UN account, and a product for one group has a hostname of its own. A product's test copy always requires sign-in (see [Staging](#staging)).

- **Staff pages**, `internal.datascience.unocha.org/<name>/`: one app for every product's staff pages, open to any UN account except guest accounts. Sign-in goes through one Entra registration. A roles function in the app (`rolesSource`, a preview feature of the Standard plan, tested on a team app in December 2026) gives every signed-in UN account other than a guest a staff role, and each product's admins a role from an Entra group; pages for named people sit under `/<name>/admin/`, open to that role. The deploy writes every route rule and each rule requires a role (a rule without one is open to anyone), so a branch can't open a page. Previews are off.
- **Products for one group**, `<name>.datascience.unocha.org`: each has its own app, Entra registration and group, such as the AIT viewers site at `ait-viewers.datascience.unocha.org`. Every hostname with a certificate appears in public certificate logs, so the team uses only names it is willing to make public.
- **One page behind sign-in for a while.** The product's list of files gives each file its level. Changing a page's level makes the build put the page on `internal.` at the same path (`/aa-tracker/<page>`), and the public address redirects there; changing it back reverses both. The repo's GitHub Pages build leaves the page out too. A page that was public stays in the repo's history and in caches, and the public address keeps serving it until the next assembly run that succeeds (up to 30 minutes, longer if a run falls back to the live copy).
- **Getting files to the staff app.** The main app's assembly job copies sites from GitHub Pages, which is public. Staff pages need a private way to reach the app instead (for example a private blob container that the repo's workflow uploads to), and are kept off GitHub Pages.
- **If the staff app gets too big** (500 MB or 15,000 files per app): large data stays out of the app, and the staff app's own API (`/api`, which is told who is signed in) reads it from private storage. A product whose pages still don't fit moves to `<name>.internal.datascience.unocha.org`, an app of its own on the same Entra registration (one more return address) for USD 9 a month; its old paths on `internal.` forward there (a Static Web App redirect rule can't carry the rest of the path, so each old page gets its own rule or a forwarding page). Someone already signed in to Microsoft usually passes the second sign-in without a prompt. The staff app's build checks size and file count as the main app's assembly job does, and stops below the plan's limits.
- **A server app** people sign in to in a browser (a chat assistant, an admin screen) also gets a hostname of its own: `<name>.internal.datascience.unocha.org` for UN accounts.
- The AA tracker's production copy stays public at `/aa-tracker/`. Its admin pages keep their passwords on GitHub Pages until there is a signed-in place for them (an [open question](#open-questions-for-the-team)).
- **Set aside.** Sign-in on the main app for a list of paths: it works, but only for pages inside the main app (an app of its own at a path stays public, since Front Door sends its requests past the main app), a page left off the list is public, and public and staff pages share one app's limits and deploys. Sign-in inside the page, with the API checking the token: it suits pages that only show what an API returns, such as the AA tracker's admin pages, but the page files stay public. A sign-in proxy run by the team: more to run and secure.

## Staging

- **Public sites use the app's preview copies**: one per open pull request, or a named copy such as `staging`, at no extra cost ([named environments](https://learn.microsoft.com/en-us/azure/static-web-apps/named-environments)). An app has up to 10, within its 2 GB. Anyone with the generated link can open one. A preview takes its configuration from its branch, so preview builds leave out production's restriction to Front Door and add `X-Robots-Tag: noindex`. A preview shows one app alone, so links between apps and the slash redirects are not checked there. No staging hostname for now.
- **Signed-in test copies.** A product can have a test copy, `chd-ds-web-<name>-test` at `<name>-test.datascience.unocha.org`, whether its production copy is public or requires sign-in. The test copy always requires sign-in, with its own Entra registration and group of testers, for USD 9 a month. It sits behind Front Door if Front Door is there; otherwise its hostname points straight at the app. It keeps the production path (`/aa-tracker/`), so links are checked as they will be (proposed). The staff app is tested the same way, at `internal-test.datascience.unocha.org`.
- **Keeping signed-in apps closed.** A signed-in app's deploy, for production or a test copy, writes the whole sign-in configuration (its Entra registration and the rule that every page needs sign-in) over whatever the branch has. The deploy step and its token sit where a branch can't change or use them: a deploy job in a separate repo that keeps the token, or a GitHub environment whose token only named branches can use.
- **Previews are off** on signed-in apps and on the production app of a product that has a test copy, so unreleased pages go only to the test copy. A preview takes its branch's sign-in rules, starts with a copy of the production app's settings (so the same Entra registration) and can't have a custom domain.
- **The first two test copies** exist as placeholders that redirect to www.unocha.org, and wait for their Entra registrations: `aa-tracker-test.datascience.unocha.org`, which would replace the password-protected development pages on GitHub Pages while the AA tracker's production stays public, and `ait-viewers-test.datascience.unocha.org`.

## MCP servers and APIs

- One hostname for public endpoints that programs call, `api.datascience.unocha.org`, with a name first in the path: the site's name where the endpoint belongs to a site (`aa-tracker`), otherwise a short name picked by hand (the KB).
- They run on App Service, because a Static Web App's own API backend is fixed at `/api` and stops a request after 45 seconds, too short for a streamed MCP answer. Front Door sends the hostname to the app if streamed answers pass through it (test 6); if not, the hostname points straight at the app and the address stays the same.
- A hostname of its own keeps the site's 404 page and slash redirects away from programs. A page on the site that calls an endpoint from the browser needs CORS headers from the app.
- The address is picked once: connectors, scripts and allow-lists hard-code it. An API keeps its old version answering while callers move to a new one.
- Only public endpoints go here. An endpoint for UN accounts or the team gets a hostname of its own, like a signed-in site. A site's own data files, such as the AA tracker's JSON, CSV and `llms.txt`, stay with the site.
- Moving today's MCP server (`chd-ds-kb-mcp`, [mcp-connectors.md](mcp-connectors.md)), in order: a Front Door route and DNS records, with the host name Front Door sends added to `KB_MCP_ALLOWED_HOSTS` (the server answers an unknown host with a 421); the app answers on both `/mcp` and `/<name>/mcp`; every caller moves (connectors, the KB's MCP staleness check, [USING.md](../docs/USING.md), the team chatbot); last, the app accepts requests only from Front Door.

## Azure names

| Thing | Name |
|---|---|
| Main app | `chd-ds-web-main` |
| A product's app of its own, public or requiring sign-in | `chd-ds-web-<name>` (`chd-ds-web-ait-viewers`) |
| A product's test copy, always requiring sign-in | `chd-ds-web-<name>-test` (`chd-ds-web-aa-tracker-test`) |
| An analysis's own app | `chd-ds-web-<slug>` (`chd-ds-web-regional-forecasts`) |
| The staff app (`internal.`), and its test copy | `chd-ds-web-internal`, `chd-ds-web-internal-test` |
| A staff product's own app (`<name>.internal.`) | `chd-ds-web-<name>-internal` |
| Front Door profile, and its endpoint (where the DNS record points) | `chd-ds-frontdoor`, `chd-ds` |
| Front Door origin group (the app behind a route) | the app's name |
| Front Door route | `route-<name or slug>`; `route-main` for the catch-all; `route-api-<name>` on `api.` |
| Front Door custom domain | the hostname with hyphens for dots (`datascience-unocha-org`) |
| Tags on every app | `tier` (`public`, `internal` or `restricted`; a test copy is `restricted`) and `repo` (`ds-aa-tracking`) |

`chd-ds-` follows the team's existing Azure names (`chd-ds-demos`, `chd-ds-token-issuer`), and `web` marks the site's apps apart from App Service apps. An app is named after its address; the `repo` tag records the repo that builds it. The main app takes the catch-all route (`/*`); each other app takes one route with three patterns (`/<name>`, `/<name>/`, `/<name>/*`). An app on a hostname of its own (the staff app, a staff product's own app, a product that requires sign-in, or a test copy) takes that whole hostname. Front Door Standard allows 100 routes and 100 origin groups.

Two older Static Web Apps exist besides the site's. `dsci-monitor`, the old pipelines-status dashboard, has had no deploy workflow since 2026-09-30 and could be deleted. Whether `chd-ds-satellite-impact-viewer` joins the site is its owner's decision.

## Before anything goes on the site

- The team's Azure role can't create Static Web Apps ([static-data-apps.md](../methods/static-data-apps.md)). The main app, the Front Door profile, each later app and each new hostname are requests to OCHA's IT team; each Entra registration and group, for each signed-in app and each test copy, is a request too.
- The pages registry's generator and the hub know only `ocha-dap.github.io` addresses. They have to learn the new ones, and record a moved repo's old pages as forwarding pages.

To test:

1. A product's app of its own and the main app behind `datascience.unocha.org`: `/<name>` without its last slash, a nested folder without its last slash (`/analyses/aa-ner-drought/app`), and a page ending in `.html`.
2. One analysis on an app of its own at `/analyses/<slug>/` while the main app serves the rest of `/analyses/`, including that analysis's address without its last slash.
3. A preview copy, built without the Front Door restriction and with the noindex header, opens at its own address while production accepts only Front Door.
4. One deploy of the main app by the assembly job, with its size check.
5. A deploy shows at once through Front Door.
6. An MCP server behind Front Door on `api.`: a streamed answer, a tool call that sends nothing for over a minute, and an idle open stream are not cut off.
7. A signed-in test copy: sign-in completes; a GitHub account, a personal Microsoft account and someone outside its test group are refused; and a branch whose configuration opens a page still deploys with every page behind sign-in; and again once the copy is behind Front Door.
8. The staff app: a UN account signs in, a guest account is refused, `/<name>/admin/` opens only for its role, the deploy refuses a route rule without a role, and a page whose level changes redirects from its public address.

## Open questions for the team

- **When Front Door is set up.** It is meant to be the only route to every app. Today `datascience.unocha.org` points straight at the main app, and the test copies' hostnames point straight at theirs. Proposed: set it up with the staff app, so the staff app and every later app start behind it; the record for `datascience.unocha.org` then changes once, to Front Door.
- **Server apps as products.** The flood exposure app (Dash, on App Service) could stay where it is, linked from the landing page, or sit at a `/<name>/` address, with Front Door sending that path to its App Service app; the app would then have to be configured for that path prefix.
- **Scheduled sites that are not products**: the AA monitoring sites for Ethiopia, Haiti, Nigeria and Somalia, Google Flood Hub, the CERF supplement review and the three mirror explorers. Proposed: they stay on GitHub Pages, linked from the landing page or the AA tracker, and one that needs to move gets an app of its own under `/analyses/`.
- **Sorting by upkeep.** Applications would be the products and the sites with a running publish schedule: 13 today (4 products and 9 scheduled sites). Analyses have none (16 of the 23 had no deploy in 30 days; teleconnections, with 38, is updated by hand as studies are added). Each application that moved would have an app of its own and a top-level name, and "product" would become a label on the landing page, so promoting a site would not change its address (the other way, `/apps/<name>/`, would). Of the 16 AA framework repos, 10 would be analyses, 4 applications and 2 stay behind passwords. The cost would stay the same; the rule and the addresses would change. The table is not re-sorted.
- **The knowledge base**: stays on GitHub Pages (proposed: it is the team's working reference, deployed many times a day, and its hub stays the full index of team sites), or moves to `/knowledge-base/`.
- **The folder name**: `/analyses/` (proposed) or `/projects/`, since a repo's site often mixes reports, apps and monitoring pages.
- **Copied into the main app, or an app of its own.** The AA tracker, republished daily, is copied into the main app; the table gives the three guessed products apps of their own. What decides it (size, an API of its own, how often a site publishes) is not settled.
- **Where the AA tracker's admin pages go**: at `internal.datascience.unocha.org/aa-tracker/admin/`, open to a role for the tracker's admins; or kept as public page files that sign in inside the page, with the tracker's proxy checking the token, since they only show what the proxy returns.
- **Hostname labels**: `internal`, `api`, a product's own name when it is for one group (`ait-viewers`), `<name>.internal` for a staff product with an app of its own, and `<name>-test` for test copies (`aa-tracker-test`).

## Every repo, and where it would go

Snapshot of 2026-11-20 for the 49 public repos in the [pages registry](pages-registry.md), which stays the record of what is published where. 48 answer at their root (`ocha-lens` returns 404). Seven more team repos have Pages on (five private, two old `pa-` repos) and are not in this table.

- **Publish schedule:** a cron workflow in the repo that publishes Pages, or "by another job" when the site was deployed nearly every day of the last 30 without one.
- **Deploys:** every Pages deploy in the last 30 days, including ones made while a site was being built (100+ means at least 100).
- **Size:** the files in the Pages source folder, or the last kept build (compressed, marked "build"). 15 repos are not measured.
- **Password pages:** declared in the pages registry, or found on 2026-11-20 by fetching each page and looking for a password field.

<details>
<summary>All 49 repos, with kind, address if it moves, app, publish schedule, size and password pages</summary>

| Repo | Kind | Address if it moves | App | Publish schedule | Deploys, 30 days | Size | Password pages | Note |
|---|---|---|---|---|---|---|---|---|
| `ds-aa-tracking` | Product | `/aa-tracker/` | `chd-ds-web-main` | daily | 100+ | 8.4 MB | `admin/`, `dev/` | Moved 30 November 2026, into the main app. Open site only (8.4 MB); dev/ would move to the signed-in test copy; admin/ keeps its password on GitHub Pages for now |
| `ds-geospatial-impact-estimates` | Product (guess) | `/impact-estimates/` | `chd-ds-web-impact-estimates` | daily | 27 | not measured | `brief/`, `experimental/`, `manuscript/`, `story-v2/`, `story-v3/`, `story/` |  |
| `ds-seas5-skill` | Product (guess) | `/seas5-alerts/` | `chd-ds-web-seas5-alerts` | monthly | 7 | not measured |  |  |
| `ds-storms-alerts` | Product (guess) | `/storm-alerts/` | `chd-ds-web-storm-alerts` |  | 3 | 16.1 MB |  |  |
| `ds-aa-bfa-drought` | Analysis | `/analyses/aa-bfa-drought/` | `chd-ds-web-main` |  | 9 | not measured | `hnrp-2027/` |  |
| `ds-aa-bfa-flooding` | Analysis | `/analyses/aa-bfa-flooding/` | `chd-ds-web-main` |  | 0 | 0.6 MB |  |  |
| `ds-aa-cub-hurricanes` | Analysis | `/analyses/aa-cub-hurricanes/` | `chd-ds-web-main` |  | 0 | 9 MB |  |  |
| `ds-aa-drought-indicators` | Analysis | `/analyses/aa-drought-indicators/` | `chd-ds-web-main` |  | 0 | not measured |  |  |
| `ds-aa-lac-dry-corridor` | Analysis | `/analyses/aa-lac-dry-corridor/` | `chd-ds-web-main` |  | 0 | 78.9 MB | `book/` |  |
| `ds-aa-ner-drought` | Analysis | `/analyses/aa-ner-drought/` | `chd-ds-web-main` |  | 0 | 32.9 MB |  |  |
| `ds-aa-npl-flooding` | Analysis | `/analyses/aa-npl-flooding/` | `chd-ds-web-main` |  | 0 | 3.9 MB |  |  |
| `ds-aa-tcd-drought` | Analysis | `/analyses/aa-tcd-drought/` | `chd-ds-web-main` |  | 4 | 7.6 MB | `evaluation_villages_2026/`, `w3_resultat_2026/` |  |
| `ds-aa-uga-flooding` | Analysis | `/analyses/aa-uga-flooding/` | `chd-ds-web-main` |  | 0 | not measured | `partner/`, `triggers/` |  |
| `ds-aa-vut-cyclones` | Analysis | `/analyses/aa-vut-cyclones/` | `chd-ds-web-main` |  | 1 | 1.6 MB |  |  |
| `ds-afro-cholera` | Analysis | `/analyses/afro-cholera/` | `chd-ds-web-main` |  | 0 | 7.2 MB |  | Its daily workflow is switched off (GitHub disabled it for inactivity); turned back on, it needs an app of its own |
| `ds-asap-trends` | Analysis | `/analyses/asap-trends/` | `chd-ds-web-main` | monthly | 0 | not measured |  | Its monthly workflow is switched off (GitHub disabled it for inactivity) |
| `ds-c3s-viz` | Analysis | `/analyses/c3s-viz/` | `chd-ds-web-main` |  | 0 | under 0.1 MB |  |  |
| `ds-eri-drought` | Analysis | `/analyses/eri-drought/` | `chd-ds-web-main` |  | 0 | not measured |  |  |
| `ds-flood-gfm` | Analysis | `/analyses/flood-gfm/` | `chd-ds-web-main` |  | 1 | 13.4 MB |  |  |
| `ds-fts` | Analysis | `/analyses/fts/` | `chd-ds-web-main` |  | 0 | not measured |  |  |
| `ds-geospatial-impact-exposure` | Analysis | `/analyses/geospatial-impact-exposure/` | `chd-ds-web-main` |  | 0 | not measured |  |  |
| `ds-onegms-public` | Analysis | `/analyses/onegms-public/` | `chd-ds-web-main` |  | 0 | 0.1 MB |  |  |
| `pa-aa-fji-storms` | Analysis | `/analyses/pa-aa-fji-storms/` | `chd-ds-web-main` |  | 0 | 23.5 MB |  |  |
| `ds-precip-intercomparison` | Analysis | `/analyses/precip-intercomparison/` | `chd-ds-web-main` |  | 2 | not measured |  |  |
| `ds-regional-forecasts` | Analysis | `/analyses/regional-forecasts/` | `chd-ds-web-regional-forecasts` |  | 0 | 144.1 MB |  | An app of its own for its size (144 MB), at the same address |
| `ds-storm-impact-harmonisation` | Analysis | `/analyses/storm-impact-harmonisation/` | `chd-ds-web-main` |  | 1 | not measured |  |  |
| `ds-teleconnections` | Analysis | `/analyses/teleconnections/` | `chd-ds-web-main` |  | 38 | not measured |  | 38 of the analyses' 56 deploys in 30 days; each would redeploy the main app. Could have an app of its own |
| `ds-aa-caf-flooding` | Stays on GitHub Pages |  |  |  | 0 | 8 MB | whole site | Password site |
| `ds-aa-eth-flooding` | Stays on GitHub Pages |  |  | daily, by another job | 67 | 0.3 MB |  | Republished on a schedule |
| `ds-aa-hti-hurricanes` | Stays on GitHub Pages |  |  | 4 times a day | 47 | not measured |  | Republished on a schedule |
| `ds-aa-mli-drought` | Stays on GitHub Pages |  |  |  | 6 | 0.2 MB (build) | `trigger-review/` | Only its landing page is open |
| `ds-aa-nga-flooding` | Stays on GitHub Pages |  |  | twice a day | 65 | 34.4 MB (build) |  | Republished on a schedule |
| `ds-aa-som-floods` | Stays on GitHub Pages |  |  | daily | 40 | 22.9 MB (build) |  | Republished on a schedule |
| `ds-acled-trends` | Stays on GitHub Pages |  |  |  | 0 | not measured | whole site | Password site |
| `ds-cerf-supplement` | Stays on GitHub Pages |  |  | daily | 63 | under 0.1 MB (build) |  | Republished on a schedule |
| `ds-external-aa-frameworks` | Stays on GitHub Pages |  |  |  | 0 | 2.2 MB | whole site | Password site |
| `ds-fewsnet-mirror` | Stays on GitHub Pages |  |  | daily | 31 | 4.9 MB (build) |  | Republished on a schedule |
| `ds-google-flood-hub` | Stays on GitHub Pages |  |  | daily | 31 | under 0.1 MB (build) |  | Republished on a schedule |
| `ds-heat-exposure` | Stays on GitHub Pages |  |  | daily | 25 | 7.8 MB (build) | `dashboard/` | Only its landing page is open |
| `ds-hnrp-mirror` | Stays on GitHub Pages |  |  | daily | 31 | 9.1 MB (build) |  | Republished on a schedule |
| `ds-ipc-mirror` | Stays on GitHub Pages |  |  | daily | 31 | 6.8 MB (build) |  | Republished on a schedule |
| `ds-knowledge-base` | Stays on GitHub Pages |  |  | daily, by another job | 100+ | 3.1 MB (build) | `systems-map/` | The team's working reference; the landing page links to it |
| `ds-longterm-outlook` | Stays on GitHub Pages |  |  |  | 5 | not measured | `outlook/` | Only its landing page is open |
| `ocha-mailchimp` | Stays on GitHub Pages |  |  |  | 0 | under 0.1 MB |  | Library documentation |
| `ds-raster-stats` | Stays on GitHub Pages |  |  |  | 0 | 5.8 MB |  | Pipeline documentation |
| `ds-rosea-thresholds` | Stays on GitHub Pages |  |  |  | 3 | 0.8 MB |  | Internal tool under development |
| `ds-storms-pipeline` | Stays on GitHub Pages |  |  |  | 0 | 1.2 MB |  | The pipeline's own dashboard |
| `ocha-lens` | Switch Pages off? |  |  |  | 0 | 56.5 MB |  | Pages serves a Python package's branch root; no page at its root. Switch Pages off? |
| `ds-pipelines-status` | Switch Pages off? |  |  | daily, by another job | 31 | 0.8 MB |  | Superseded by the pipeline registry: switch Pages off? |

</details>
