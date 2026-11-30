---
content_type: infrastructure
last_reviewed: "2026-09-14"   # bump when a human verifies the page is still accurate
---

# MCP servers & claude.ai custom connectors

How to expose a tool to Claude as a **remote MCP server** that the team adds as a **custom
connector in claude.ai** (Team/Enterprise). Captured while building the KB MCP server
(`mcp_server/` — search/read the KB + read-only DB/blob); the implementation + deploy runbook
live there (`mcp_server/README.md`, `mcp_server/DEPLOY.md`). Researched mid-2026 against
Anthropic's connector docs + the MCP authorization spec (2025-06-18 / 2025-11-25) — re-verify,
this area moves.

## Connect to the live server (public tier)

**Endpoint:** `https://chd-ds-kb-mcp.azurewebsites.net/mcp` — public, **no auth**, **read-only**.

- **claude.ai (Team/Enterprise):** an org **Owner** → *Settings → Connectors → Add custom
  connector* → name `ds-knowledge-base`, paste the URL, choose **No authentication**, save.
  Members then toggle it on. (Authless = a shared URL works for anyone who has it — acceptable
  here because everything it serves is already public on GitHub.)
- **Claude Code (CLI):** `claude mcp add --transport http ds-kb https://chd-ds-kb-mcp.azurewebsites.net/mcp`
  (no token). `search_kb` / `read_kb_page` / `get_index` / `grep` / `glob` / `read_file` /
  `list_dir` / `fetch_repo_file` and the AA tracker tools (`aa_overview`, `aa_framework`,
  `aa_data`, `aa_guide`) then become available.
- **OCHA first (D105):** the server tells every client at connect time that "the framework"
  for a country means the OCHA/CERF one in `frameworks/`; `search_kb` tags and groups
  `external-frameworks/` hits (other organisations') last, and opening such a page prepends a
  banner naming the org and OCHA's own framework(s) for that country.
- **AA portfolio questions go to the AA tracker (D125).** The `aa_*` tools read
  [ds-aa-tracking](https://ocha-dap.github.io/ds-aa-tracking/)'s open files live: `aa_overview`
  (the map's headline figures + the counting rules), `aa_framework(country_iso3, hazard)` (one
  framework: versions, trigger tables, windows, activations, funding), `aa_data(file, filters)`
  (frameworks, versions, activations, prearranged-funding, cofinancing, funds) and
  `aa_guide(section)`. Every answer carries the tracker's data snapshot time and its "under
  development" caveat. `frameworks/` and `catalog.md` are a copy frozen on 2026-09-28: their
  search hits are tagged and opening one prepends a banner pointing at the `aa_*` tools.
- **The AA tracker on its own (EXPERIMENTAL):** `https://chd-ds-kb-mcp.azurewebsites.net/aa-tracker/mcp`
  — the same four tools with AA-only instructions and none of the KB's, for people outside the
  team (no auth, read-only, public data only). **Being tested with a small group; not an
  official OCHA service yet; may change or go offline without notice.** The server calls itself
  "OCHA AA tracker (experimental)", its instructions say so, and every answer starts with that
  notice (the `aa_*` tools on the KB endpoint carry it too). Shared by link with testers only
  until the test is done; not listed in any MCP directory or on the tracker's site yet. Same process as the KB endpoint, so no extra Azure
  resource; `KB_MCP_AA_PREFIX=off` turns it off. Its calls log to `kb_usage.events` with
  session `aa-endpoint:<client>`. The internal tier does not serve it (its KB endpoint has the
  tools behind the token).
- **Verify it's up:** `python mcp_server/deploy/check_remote.py https://chd-ds-kb-mcp.azurewebsites.net/mcp`
  (prints the tool list + a sample `search_kb`, and `aa_overview` when the tools are there);
  the same script on `…/aa-tracker/mcp` checks the standalone endpoint.
- **The served KB tree self-refreshes from `main`** (D100, `mcp_server/refresh.py`): on both
  deployed apps the server polls GitHub for `main`'s HEAD every 15 min and atomically swaps in
  the new tree (the repo is public — no credential involved), so merged pages reach every
  consumer within ~15 min. The `kb_version` tool reports the served sha + last check/refresh.
  One thing a swap does NOT cover: **`mcp_server/` code changes** (the process never re-imports
  itself) — those still need a human `mcp_server/deploy/redeploy_*.sh`. The internal app's
  **Drive corpus is also automatic since 2026-09-14 (D104)**: the internal repo's daily
  `drive-sync` workflow *pushes* `drive/` + `style-reference/` to the server's bearer-gated
  `/internal-sync` route, which swaps a persistent store (`/home/kb-internal-store`) and rebuilds
  the served tree within seconds; `kb_version` shows the served internal-corpus sha next to the
  KB sha. The daily `mcp-staleness.yml` check remains as the watchdog (`kb-mcp-stale` issue): it
  firing now means self-refresh itself is broken — check `kb_version`'s `last error` first.

## What it can and cannot access (verified 2026-06-26)

The live public tier runs with **infra OFF and no read credentials** — the Azure app
settings carry `KB_MCP_TRANSPORT` (no `DSCI_AZ_*`, no `KB_MCP_ENABLE_INFRA`, no
`KB_MCP_AUTH`), and the access-restriction is open (the earlier IP lock was removed). Confirmed
two ways: reading the live app config, **and** driving the server's own tools against itself.
One caveat since that verification: both tiers now also carry **`KB_USAGE_TIER` +
`KB_USAGE_DB_URL`** for per-tool-call usage telemetry ([usage.md](usage.md)) — a DB *write*
credential (intended INSERT-only into `kb_usage.events`; currently still the broader
`dbwriter` login — see the interim note in usage.md). It grants no read access to team data. Its host is the dev private-endpoint address, not the hostname (set 2026-09-29; see [mcp_server/DEPLOY.md](../mcp_server/DEPLOY.md) §3) — with the hostname, telemetry silently stopped from 2026-09-24/25 to 09-29.

**CAN reach (read-only):**
- The **public** `OCHA-DAP/ds-knowledge-base` repo tree — every KB page, generated index,
  `scripts/`, and the public-source full-text under `raw/` (all already on GitHub).
- **Public** GitHub files via `fetch_repo_file` (default org OCHA-DAP) — to follow a page's
  `code_ref` / `source_repo` into spoke code.

**CANNOT reach (by design, probe-confirmed):**
- **No database, no blob.** `run_sql` / `list_blobs` / `read_blob` are **not even registered**
  (infra gate off), and the box holds **no `DSCI_AZ_*` creds** — nothing to query with.
- **The private companion repo** `OCHA-DAP/ds-knowledge-base-internal` (Drive manifest + content):
  `fetch_repo_file` is unauthenticated, so private repos 404.
- **The gitignored `drive/` store**: never in the deploy archive (`glob drive/**` → none).
- **Secrets / `.env` / `.git`**: none on the box (`read_file('.env')` / `.git/config` →
  "No such file"). The only `*secret*` / `*.pem` / `PRIVATE KEY` hits are public PyPI packages in
  the deployed venv; every `AZURE_CLIENT_SECRET` / `DSCI_AZ_*` hit is a variable **name** in
  docs/code, never a value.
- **Anything outside the repo root**: all file tools resolve through a path-traversal guard
  (`mcp_server/_paths.safe_resolve`); `../` and absolute escapes are rejected.

The only Drive-related thing it serves is the public pointer `infrastructure/drive-index.md`.
Full classification rules: [docs/PRIVACY.md](../docs/PRIVACY.md).

## What claude.ai actually requires (the load-bearing facts)

claude.ai's connector client is a **full MCP-native OAuth client**. It will **not** accept a
static token, a custom header, or a cookie/header identity-aware proxy — **App Service "Easy
Auth" and plain Cloudflare Access fail the handshake.** To connect with org login the endpoint
must speak the spec:

- **Streamable HTTP over public HTTPS**, reachable from Anthropic's IP ranges (you allowlist
  *them* — a VPN-only or you-IP-locked server can't be a connector).
- On an unauthenticated call, **`401` + `WWW-Authenticate: Bearer … resource_metadata="…"`** (RFC 9728).
- **Protected Resource Metadata** at `/.well-known/oauth-protected-resource[/<path>]` naming the AS.
- **AS discovery** via RFC 8414 or OIDC; **OAuth 2.1 + PKCE**, **RFC 8707** resource indicators.
- **Client registration** via DCR (RFC 7591), CIMD, or a pre-configured client (claude.ai UI:
  Advanced → OAuth Client ID/Secret). You can't paste a bare client_id and skip OAuth.
- Org **Owner** enables connectors org-wide and adds the URL; each member authenticates
  individually (per-user delegated OAuth — Claude inherits their permissions). No URL allowlist;
  a private self-hosted connector needs no directory listing or review.

There is also a truly **authless** mode (no auth on any method) that does connect — fine for
non-sensitive tooling where a secret URL is acceptable, useless when you need to know *who*.

## Entra is the constraint → FastMCP's OAuth proxy in front of it

Microsoft **Entra ID has no DCR, doesn't serve the RFC 8414 path, and rejects the RFC 8707
`resource` param**, so claude.ai **cannot point straight at Entra**. The working pattern (what
the KB server uses): run **FastMCP's `AzureProvider` / `OAuthProxy`** (standalone `fastmcp`
package ≥3) as the server's auth layer. It presents spec-compliant OAuth (DCR + PRM + PKCE) to
claude.ai while holding **one pre-registered Entra app** behind it and issuing its own
short-lived tokens. Key gotchas:

- The Entra app's **redirect URI is the FastMCP server's callback** — `<base_url>/auth/callback`
  — **not** claude.ai's. claude.ai's redirect (`https://claude.ai/api/mcp/auth_callback`) is
  configured in the provider's `allowed_client_redirect_uris`, not on the Entra app.
- Deploy as normal **app code** (uvicorn serving `fastmcp`'s `http_app`), **not** Easy Auth.
- The bundled `mcp.server.fastmcp` ships only a token *verifier*; `AzureProvider` is in the
  standalone `fastmcp` package.

Least-code alternative: a hosted MCP-OAuth gateway (WorkOS AuthKit / Stytch / Descope /
Scalekit) as the AS, federating to Entra — adds a third-party identity broker.

## Two servers — public + internal (both live; internal is token-gated)

There are **two** KB MCP servers from one codebase (`mcp_server/`), separated by what
they can reach (env-gated). **Both are live.** (What remains Entra-blocked is only making the
*internal* tier a claude.ai connector — the OAuth path; its token path is live.) Both run on
**Azure App Service** in RG `IMB-CHD-DataScience-EastUS2` (see [deployments.md](deployments.md)):

- **Public tier — `chd-ds-kb-mcp` · LIVE · authless.** `https://chd-ds-kb-mcp.azurewebsites.net/mcp`.
  Serves the **public** repo with KB + Claude-Code-style code-nav tools; **no credentials, infra
  OFF.** How to connect and the verified access boundary are above
  ([Connect](#connect-to-the-live-server-public-tier) · [What it can and cannot access](#what-it-can-and-cannot-access-verified-2026-06-26)).
- **Internal tier (HOSTED) — LIVE (2026-06-29): `chd-ds-kb-mcp-internal`.** A *hosted,
  shareable* streamable-HTTP endpoint on B2 `DsciAppServicePlan-Dev` with **infra ON**
  (`run_sql`/`list_blobs`/`read_blob` over read-only `DSCI_AZ_*` against prod+dev) **+ Drive
  extracts** (`KB_ROOT` = bundled internal repo) **+ `run_python`** (`KB_MCP_ENABLE_PYTHON=1` —
  sandboxed, credential-free Python for analysis). Locked by **`KB_MCP_AUTH=token`** (shared bearer
  `KB_MCP_STATIC_TOKEN`) — internet-reachable but 401 without the token. Reached only by the
  password-gated KB chatbot's `/private` page (which holds the token) — that's
  **`chd-ds-kb-chat`** at `https://chd-ds-kb-chat.azurewebsites.net` (source repo
  [`OCHA-DAP/ds-kb-chatbot`](https://github.com/OCHA-DAP/ds-kb-chatbot), private; model per tier
  via `KB_CHAT_{PUBLIC,PRIVATE}_MODEL` — public runs Sonnet 5, private runs **Fable 5.1** since
  2026-09-14; see [deployments.md](deployments.md)). The chatbot tags its MCP calls with
  `X-KB-Client: kb-chatbot/<tier>` so [usage telemetry](usage.md) can tell it apart from
  connectors (D104). Not a claude.ai connector
  (those need OAuth, still Entra-blocked). Verified end-to-end: a `/private` question ran `run_sql`
  against the prod DB.
  - **Creds are env-var, no managed identity:** `ocha-stratus.get_engine` reads
    `DSCI_AZ_DB_{DEV,PROD}_{HOST,UID,PW}` (+ blob SAS) from the environment — set as app settings
    (read creds only, never `*_WRITE`). `ocha-stratus` pulls a heavy stack
    (pandas/pyarrow/geopandas/dask/xarray) → large build; raise `WEBSITES_CONTAINER_START_TIME_LIMIT`.
  - *Precedent:* `chd-ds-kb-mcp-dbtest` did this briefly on 2026-06-24 then was deleted for being
    unauthenticated (in `az webapp deleted list`). The `KB_MCP_AUTH=token` lockdown is what made
    redoing it safe.

- **Staff data endpoint + staff Python box (TEST, D128).** A third and fourth use of the same code,
  for the chatbot's `/staff` page (OCHA staff without a Claude subscription): live, read-only access
  to the tables in `mcp_server/staff/catalog.yml` only (a SQL gate enforces it), and `run_python`
  on a separate box with no credentials that reads data through the endpoint's API. Not the internal
  tier: no Drive, no internal KB, no blob. See
  [`mcp_server/README.md`](../mcp_server/README.md#staff-data-endpoint--staff-python-box-test-d128).

Full requirements, the Entra app-registration checklist, and deploy commands:
[`mcp_server/DEPLOY.md`](../mcp_server/DEPLOY.md).
