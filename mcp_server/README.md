# KB MCP server

An [MCP](https://modelcontextprotocol.io/) server that lets a Claude client answer
team-knowledge questions over this knowledge base — and, when explicitly enabled,
query our infra read-only. The intended surface is a **claude.ai custom connector**
(Team/Enterprise): each teammate adds the hosted server in their own Claude.

## Two servers: public + internal (both live)

**Two** deployments of this one codebase, separated by what they can reach (env-gated —
see [Environment](#environment)). Both are live.

| | **Public — `chd-ds-kb-mcp`** | **Internal — `chd-ds-kb-mcp-internal`** |
|---|---|---|
| Status | ✅ **LIVE** · `https://chd-ds-kb-mcp.azurewebsites.net/mcp` (+ the AA tracker alone at `/aa-tracker/mcp`, **experimental**, D125) | ✅ **LIVE** (2026-06-29) · `https://chd-ds-kb-mcp-internal.azurewebsites.net/mcp` |
| Auth | none (authless) | **`KB_MCP_AUTH=token`** (shared bearer) — 401 without it |
| Tools | KB + code-nav + AA tracker (`aa_*`) | the same **+** read-only DB/blob (`run_sql`/`list_blobs`/`read_blob`) + internal Drive extracts |
| Can reach | the **public** repo + **public** GitHub | the above **+** the team Postgres/blob (read role) + internal Drive content |
| Credentials on box | **none** | `DSCI_AZ_*` **read** creds (server-side) |
| `KB_MCP_ENABLE_INFRA` | off | on |
| Reached by | claude.ai connector / Claude Code | the KB chatbot's `/private` page (holds the token) |

The public tier holds **no credentials**, so it's safe to run authless — everything it serves is
already public on GitHub. The internal tier is infra-on (DB/blob + internal content), so it sits
behind the shared-bearer token (a fail-closed guard refuses to start `infra on + auth off`); the
`DSCI_AZ_*` **read** creds live server-side, never exposed to the user or model. A claude.ai
*custom connector* to the internal tier would still need Entra OAuth (`AzureProvider`) — that path
remains blocked on the Entra app registration — but the token path covers the trusted
server-side caller (the chatbot).

## Staff data endpoint + staff Python box (TEST, D128)

Two further uses of this code, for the **staff chatbot** (ds-kb-chatbot `/staff`): OCHA staff without a
Claude subscription get the Centre's endorsed data, methods and analysis. Neither is the internal tier,
and neither serves the internal KB or Drive.

| | **Staff data endpoint** (`KB_MCP_STAFF=1`) | **Staff Python box** (`KB_MCP_PY_STAFF=1`) |
|---|---|---|
| What | `data_catalog`, `describe_table`, `query` at `/staff/mcp`; an API at `/staff/api/{query,catalog}` for the Python box | `run_python` with `from ocha_data import query`; files saved in `out/` kept 24 h at `/files/<name>` |
| Reads | live, read-only: **only** the tables in [`staff/catalog.yml`](staff/catalog.yml) (prod + dev) | the data endpoint's API, nothing else of ours |
| Auth | own bearers: `KB_MCP_STAFF_TOKEN` (MCP, the chatbot), optional `KB_MCP_STAFF_PARTNER_TOKEN` (MCP, an outside partner: same tools and tables, removable on its own with [`deploy/partner_token.sh`](deploy/partner_token.sh)), `KB_MCP_STAFF_API_TOKEN` (API) — whatever `KB_MCP_AUTH` is | `KB_MCP_AUTH=token` (`KB_MCP_STATIC_TOKEN`, held by the chatbot) |
| Credentials on box | the DB **read** logins (`DSCI_AZ_DB_*`), on a box that reaches the private endpoints | **none**: refuses to start with `DSCI_AZ_*`, `AZURE_*` or usage creds |
| Host | `chd-ds-kb-mcp-internal` (on the private network; mounted at `/staff` beside the internal tier, [`deploy/redeploy_internal.sh`](deploy/redeploy_internal.sh)) | slot `staff-py` on `chd-ds-demos` ([`deploy/redeploy_staff_py.sh`](deploy/redeploy_staff_py.sh)) |

**The catalogue is the boundary.** The read logins can read far more than it lists (on dev the read
login is in `pg_read_all_data`), so [`staff/sql_gate.py`](staff/sql_gate.py) decides what runs: Postgres's
own parser (pglast), one plain SELECT, only listed parse-node types, every relation schema-qualified
and catalogued (a bare name only for a CTE in scope), only listed functions, casts to plain types
only, no column-style function calls. Behind it: a server-side cursor (DECLARE takes only
SELECT/VALUES), a READ ONLY transaction with standard string literals pinned, statement / lock / idle
timeouts (`SET LOCAL`), row and byte caps (2,000 rows / 5 MB for the MCP, 250,000 rows / 100 MB for
the API; the reply says which stopped it) and at most `KB_STAFF_MAX_CONCURRENT` (3) queries at once. `python -m mcp_server.staff.catalog --check` sorts every
live table into readable / excluded on purpose / new (unreviewed, not readable).

**The Python box holds nothing worth taking.** Its three settings (its bearer, the API token, the API
address) each reach only what a chat user already reaches, so they are assumed known. It serves
`run_python` only, and on Linux refuses to start unless it runs as root (so the sandbox runs as
another user). Runs are one at a time; every process the sandbox user leaves is killed after each run;
the file store is a fresh 0700 directory made at start, before any code runs; files are read (and
served) with `O_NOFOLLOW` from a directory opened `O_NOFOLLOW`, must be regular single-link files
under 20 MB of an allowed type. The chatbot fetches them with the box's bearer and shows them behind
its own login.

Tokens: [`deploy/staff_tokens.sh`](deploy/staff_tokens.sh) (three random tokens set on the three apps,
never printed). Tests: `python -m pytest mcp_server/staff -q` (the gate's bypass list, the executor on
a throwaway Postgres via pgserver, the Python box's file handling).

## Tools

| Tool | Creds? | What it does |
|---|---|---|
| `search_kb(query, …)` | no | Grep the KB markdown; ranked pages + line snippets. Hits are tagged `[OCHA/CERF framework — frozen copy …]` / `[EXTERNAL — <org>; not OCHA/CERF]`; external-frameworks/ hits are grouped last (before the `max_results` cut, small reserved quota) — D105 |
| `read_kb_page(path)` | no | Return one page verbatim (repo-relative path); an external-frameworks/ page gets a not-OCHA banner naming the org + OCHA's own framework(s) for the country (also on `read_file`); a `frameworks/` page or catalog gets a frozen-copy banner pointing at the `aa_*` tools (D125) |
| `get_index(which)` | no | A generated index: `catalog` (OCHA/CERF framework pages — frozen copy, D125) / `catalog-global` (all orgs — cross-org questions only) / `dependency-graph` / `db-schema` / `db-schema-dev` / `pipeline-registry` |
| `glob(pattern)` | no | Find repo files by glob (`**/*.py`, `*drought*.md`) |
| `grep(pattern, path, glob, …)` | no | Regex content search across the repo (ripgrep-style) |
| `read_file(path, offset, limit)` | no | Read any repo file with line numbers + ranges (markdown, `scripts/` code, `raw/` text) |
| `list_dir(path)` | no | List a repo directory |
| `kb_version()` | no | The served tree's git sha + self-refresh status (last check/refresh, last error) |
| `fetch_repo_file(repo, path, ref)` | no | Follow `code_ref`/`source_repo` into a **public** GitHub spoke repo (private → 404) |
| `aa_overview()` | no | The AA tracker's headline figures (as its map shows them) + the counting rules — the start for any AA portfolio question (D125, `aa_tools.py`) |
| `aa_framework(country_iso3, hazard, version)` | no | One country's framework(s) from the tracker's map data: lifecycle, pre-arranged now, activations, versions with trigger tables, windows, backtests, partners (current version in full, others brief) |
| `aa_data(file, country_iso3, hazard, year, layer, columns)` | no | Filtered rows (CSV) of a tracker data file — frameworks / versions / activations / prearranged-funding / cofinancing / funds — with the file's own description |
| `aa_guide(section)` | no | A section of the tracker's `llms.txt`: counting-rules / vocabulary / data-files / map-data / all |
| `run_sql(query, stage, row_limit)` | **yes**, gated | SELECT/WITH-only Postgres query (`prod`/`dev`), row-capped + time-bounded |
| `list_blobs(prefix, stage, container)` | **yes**, gated | List blob names under a prefix |
| `read_blob(blob_name, stage, container)` | **yes**, gated | Shape + head of a `.parquet`/`.csv` blob |
| `run_python(code, timeout_s)` | **gated** (`KB_MCP_ENABLE_PYTHON`) | Sandboxed Python for analysis — scrubbed/credential-free env, isolated temp cwd, CPU/mem/process/time limits, privilege drop. pandas/numpy importable. Has outbound internet (public data) but **no credentials** (can't reach the DB/blob/Drive). See `exec_tools.py`. |

The `aa_*` tools read the AA tracker's open files over HTTPS (`KB_AA_TRACKER_BASE`, cached
`KB_AA_TRACKER_TTL` s, default 1 h; a failed refresh serves the last copy with a note), on every
tier. On an HTTP box without auth (the public tier) they are also served on their own, with
AA-only instructions, at `KB_MCP_AA_PREFIX` + `/mcp` (default `/aa-tracker/mcp`) — one
process, two FastMCP apps under one Starlette parent (`_serve_mounted`).

The infra tools are registered **only** when `KB_MCP_ENABLE_INFRA` is set. Read access
is via `ocha-stratus` with the read role (`stratus.get_engine(stage, write=False)`),
never the `_WRITE` creds — same path as `scripts/gen_db_schema.py`.

## Run locally (KB-only, stdio)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r mcp_server/requirements.txt          # or just `mcp pyyaml` for KB-only
python -m mcp_server.server                          # stdio
```

Point a stdio MCP client at it (Claude Desktop config, or `mcp` dev inspector). To
also expose the read-only infra tools (needs the `DSCI_AZ_*` read env + `PGSSLMODE=require`):

```bash
KB_MCP_ENABLE_INFRA=1 python -m mcp_server.server
```

## Run as a remote server (Streamable HTTP)

```bash
KB_MCP_TRANSPORT=streamable-http PORT=8000 python -m mcp_server.server
# or: docker build -f mcp_server/Dockerfile -t kb-mcp . && docker run -p 8000:8000 kb-mcp
```

Streamable HTTP is the transport claude.ai custom connectors use. The MCP endpoint
is served at **`/mcp`** — the connector URL is `https://<your-host>/mcp`.

## Environment

| Var | Default | Notes |
|---|---|---|
| `KB_ROOT` | repo root | Where the KB markdown lives (image sets `/app`) |
| `KB_MCP_TRANSPORT` | `stdio` | `stdio`, or `streamable-http`/`http` (served at `KB_MCP_PATH`, default `/mcp`) |
| `KB_MCP_ENABLE_INFRA` | unset (off) | Set `1`/`true` to register infra tools |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | Bind for the HTTP transport |
| `KB_MCP_AUTH` | unset (no auth) | `token` → shared bearer (needs `KB_MCP_STATIC_TOKEN`); `azure` → Entra OAuth (connector mode; needs the four below) |
| `KB_MCP_STATIC_TOKEN` | — | The shared secret when `KB_MCP_AUTH=token`; callers send `Authorization: Bearer <secret>` |
| `AZURE_TENANT_ID` / `AZURE_CLIENT_ID` / `AZURE_CLIENT_SECRET` | — | The Entra app registration (the connector auth) |
| `KB_MCP_BASE_URL` | — | Public https base, e.g. `https://chd-ds-kb-mcp.azurewebsites.net` |
| `KB_MCP_AZURE_SCOPES` | — | Required scope(s), e.g. `api://<client_id>/mcp.access` |
| `DSCI_AZ_DB_{PROD,DEV}_{HOST,UID,PW}` | — | DB **read** creds (no `_WRITE`) |
| `DSCI_AZ_BLOB_{DEV,PROD}_SAS` | — | Blob **read** SAS (no `_WRITE`) |
| `PGSSLMODE` | `require` | Azure PG requires it |
| `KB_MCP_ENABLE_PYTHON` | unset (off) | Set `1`/`true` to register `run_python` (sandboxed analysis) |
| `KB_MCP_AA_PREFIX` | `/aa-tracker` | Mount point of the standalone AA tracker endpoint on an HTTP box without auth; `off` disables it |
| `KB_AA_TRACKER_BASE` / `KB_AA_TRACKER_TTL` | `https://ocha-dap.github.io/ds-aa-tracking/` / `3600` | Where the `aa_*` tools read the tracker's open files, and the cache lifetime (s) |
| `KB_USAGE_TIER` | `unknown` | Tags telemetry rows: `internal` / `public` (per deployment) |
| `KB_MCP_STAFF` / `KB_MCP_STAFF_PREFIX` | off / `/staff` | Mount the staff data endpoint (needs `KB_MCP_STAFF_TOKEN` + `KB_MCP_STAFF_API_TOKEN`, 32+ chars, different from each other and from `KB_MCP_STATIC_TOKEN`) |
| `KB_STAFF_STATEMENT_TIMEOUT_S` / `KB_STAFF_MAX_CONCURRENT` | `30` / `3` | Per-query timeout and concurrent queries on the staff endpoint |
| `KB_MCP_PY_STAFF` | off | The staff Python box (needs `KB_MCP_ENABLE_PYTHON=1`, `KB_MCP_AUTH=token`, `KB_MCP_PY_DATA_URL`, `KB_MCP_PY_DATA_TOKEN`; refuses credentials) |
| `KB_USAGE_DB_URL` | unset (off) | Telemetry write conn (the **INSERT-only** `kb_usage_writer` role). Unset → usage logging no-ops. The read-only posture is preserved: this is a *separate, least-privilege* credential, not the `DSCI_AZ_*` read creds. See [usage telemetry](../infrastructure/usage.md) + `deploy/usage_schema.sql`. |

## Auth (the real boundary)

claude.ai custom connectors are **MCP-native OAuth clients** — a static token, custom header,
or cookie/header proxy (App Service "Easy Auth", plain Cloudflare Access) does **not** work.
For a **trusted server-side caller** (like the KB chatbot's private tier), OAuth isn't needed:
`KB_MCP_AUTH=token` + `KB_MCP_STATIC_TOKEN` (shared bearer) locks the endpoint — this is how
the live internal tier runs. The credentials being server-side means the endpoint's own auth
is the entire boundary, so
**do not deploy with `KB_MCP_ENABLE_INFRA` on until real auth (token or OAuth) is in place**.
Recommended path: **FastMCP's `AzureProvider`/`OAuthProxy` in front of one Entra app** (Entra
itself lacks DCR/RFC-8414/RFC-8707, so claude.ai can't point straight at it). Full requirements,
the Entra setup, and alternatives are in **[DEPLOY.md](DEPLOY.md) § Auth**. Org-level connector
visibility in claude.ai is *not* a substitute — it controls who sees the connector, not who can
hit the wire.

## Self-refresh of the served KB (D100)

The deployed apps serve a deploy-time zip and have no CI redeploy, so the served KB used to
silently lag `main` (D99: 236/429 pages missing). Now [`refresh.py`](refresh.py) polls GitHub
for `main`'s HEAD (default every 15 min; the repo is public → **zero credentials**) and, on a
new sha, downloads the tarball, re-attaches the internal carryover dirs (`drive/`,
`style-reference/`), and atomically swaps the tree all tools serve from. On by default **only
when `WEBSITE_HOSTNAME` is set** (App Service) — a local run serves the local checkout;
`KB_SELF_REFRESH=1/0` overrides. The redeploy scripts stamp `.kb-refresh-sha` so a fresh deploy
skips the boot download. `kb_version` reports the served sha + last check/refresh/error.
Server **code** changes still need a redeploy — the process never re-imports itself. Watchdog:
`.github/workflows/mcp-staleness.yml`.

### The internal Drive corpus is pushed, not pulled (D104)

The private extracts (`drive/`, `style-reference/`) can't be pulled the way the public tree is —
private repo, no credential on the box, no `git` binary — so the internal repo's daily
`drive-sync` workflow **pushes** them: `POST /internal-sync` (bearer = `KB_MCP_STATIC_TOKEN`,
header `X-KB-Internal-Sha: <internal repo commit>`, body = `.tar.gz` whose top level is exactly
`drive/` + `style-reference/`). The route exists only under `KB_MCP_AUTH=token`.
`refresh.apply_internal_store()` extracts and validates the tarball on **local disk** (seconds),
keeps only the single `corpus.tgz` + `.kb-internal-sha` stamp in the persistent store
(`KB_INTERNAL_STORE`; default `/home/kb-internal-store` on App Service — `/home` is an SMB share
that survives restarts but where writing thousands of small files takes many minutes; the first
live push extracted there and hung), and rebuilds the served tree in the background; after a
restart the tarball is re-extracted locally on the first poll tick; the poll loop also swaps whenever the store's stamp differs from what the tree
carries, so a failed rebuild self-heals on the next tick. The POST validates the tarball
synchronously (400 on a bad one) and returns **202 immediately**; persisting to the share and the
rebuild run in a background thread (the first live pushes showed the persist phase alone can take
~10 min on `/home`, and App Service drops idle responses at ~230 s). `GET /internal-sync` (same
bearer) returns `{store_sha, store_synced_at, served_internal_sha, pending_sha, …}` — the
workflow polls it until the served corpus is its HEAD, and skips the upload when it already is
(so it also heals after a restart or redeploy). A second push while one is pending gets 409. A box with no store serves the deploy-bundled corpus exactly as before.
Cap: `KB_INTERNAL_SYNC_MAX_MB` (default 512).

## Status

- **Phase 1 — KB tools, local:** done. Verified over both stdio and streamable-http.
- **Phase 2 — read-only infra:** done & validated against the live **dev** DB + blob
  (`run_sql`, `list_blobs`, `read_blob`). Prod reads work the same way but are intentionally
  left to explicit, allowlisted use.
- **Phase 3 — public tier LIVE (2026-06-24):** **`chd-ds-kb-mcp`** (App Service in
  `IMB-CHD-DataScience-EastUS2`, on the existing `DsciAppServicePlan-Dev`), **authless** at
  `https://chd-ds-kb-mcp.azurewebsites.net/mcp`. Serves the **public** `OCHA-DAP/ds-knowledge-base`
  repo with KB + Claude-Code-style code-nav tools (search / grep / glob / read_file / list_dir +
  fetch_repo_file into public spokes). **No credentials; infra OFF.** Safe to expose authless
  because the repo is public — the `visibility: internal` flag only governs the *generated public
  site*, not GitHub visibility. **By design** the public tier also serves the committed
  `db-schema*.md` / `pipeline-registry.md` snapshots: they're public-repo content, and it's *live*
  DB/blob access (gated behind `KB_MCP_ENABLE_INFRA` + auth) — not these static snapshots — that's
  protected.
- **Phase 4 — hosted internal tier LIVE (2026-06-29): `chd-ds-kb-mcp-internal`.** Infra ON
  (read-only DB/blob) + internal Drive extracts + `run_python` (`KB_MCP_ENABLE_PYTHON=1`),
  locked by **`KB_MCP_AUTH=token`** + `KB_MCP_STATIC_TOKEN` (shared bearer — 401 without it).
  Reached by the KB chatbot's `/private` page, which holds the token. Verified end-to-end:
  a `/private` question ran `run_sql` against the prod DB. (History: `chd-ds-kb-mcp-dbtest`
  proved the deploy on 2026-06-24 but was deleted the same day for being unauthenticated —
  the token lockdown is what made redoing it safe.) Entra registration remains the blocker
  only for the *claude.ai connector OAuth* path to this tier.

### Credentials (DB/blob)

`ocha-stratus.get_engine` builds `postgresql+psycopg2://uid:pw@host/postgres` **purely from env
vars** — `DSCI_AZ_DB_{DEV,PROD}_{HOST,UID,PW}` (+ `DSCI_AZ_BLOB_{DEV,PROD}_SAS`). **There is no
managed-identity / `az login` fallback** — the creds must be in the process environment, so a
hosted app must have them set as app settings (prefer Key Vault refs; **read creds only, never
`*_WRITE`**).
