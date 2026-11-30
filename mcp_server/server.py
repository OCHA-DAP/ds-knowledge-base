"""The MCP server: KB tools (always), infra tools (gated), Entra OAuth (gated).

Uses the standalone `fastmcp` package — its AzureProvider is what lets a claude.ai
custom connector authenticate against Microsoft Entra (Entra alone can't be a connector
auth server; the provider fronts it). Same tool set over stdio (local) or Streamable
HTTP (hosted).

    python -m mcp_server.server                                   # stdio, KB-only, no auth
    KB_MCP_ENABLE_INFRA=1 python -m mcp_server.server              # + read-only infra tools
    KB_MCP_TRANSPORT=streamable-http PORT=8000 python -m mcp_server.server   # remote, no auth
    KB_MCP_TRANSPORT=streamable-http KB_MCP_AUTH=azure ... python -m mcp_server.server  # connector

Environment:
    KB_ROOT              path to the KB repo (default: this file's repo root)
    KB_MCP_TRANSPORT     'stdio' (default), 'streamable-http' / 'http'
    KB_MCP_PATH          HTTP path for the MCP endpoint (default '/mcp')
    HOST / PORT          bind for HTTP transport (default 0.0.0.0:8000)
    KB_MCP_ENABLE_INFRA  '1' to expose run_sql/list_blobs/read_blob (needs DSCI_AZ_* read env)
    KB_MCP_ENABLE_PYTHON '1' to expose run_python — sandboxed Python for analysis (scrubbed
                         env, no creds, resource/time limits). Same auth gate as infra.
    KB_MCP_AA_PREFIX     where the standalone AA tracker endpoint is mounted on an HTTP box
                         without auth (default '/aa-tracker' → '/aa-tracker/mcp'; 'off' to
                         disable). The aa_* tools are on the KB endpoint regardless (D125).
    KB_AA_TRACKER_BASE / KB_AA_TRACKER_TTL   tracker file URL / cache seconds (aa_tools.py)
    KB_SELF_REFRESH      '1'/'0' force runtime self-refresh of the served KB tree on/off
                         (default: on iff WEBSITE_HOSTNAME set — i.e. deployed boxes track
                         the public repo's main, local runs serve the local checkout).
                         Tuning (KB_REFRESH_INTERVAL/_REPO/_BRANCH/_CARRYOVER/_DIR): refresh.py.
    KB_MCP_AUTH          'token' (shared bearer secret KB_MCP_STATIC_TOKEN) | 'azure'
                         (Entra OAuth) | unset (no auth — local/dev only)
      KB_MCP_STATIC_TOKEN      shared secret when KB_MCP_AUTH=token; callers send
                               `Authorization: Bearer <secret>` (locks an infra HTTP
                               endpoint without OAuth, for a trusted server-side caller)
      AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET   the Entra app registration
      KB_MCP_BASE_URL          public https base, e.g. https://chd-ds-kb-mcp.azurewebsites.net
      KB_MCP_AZURE_SCOPES      comma-sep required scopes, e.g. api://<client_id>/mcp.access
      KB_MCP_ALLOWED_REDIRECTS comma-sep client redirect URIs (defaults cover claude.ai + Claude Code)

Two safety gates, both default-off: infra tools require KB_MCP_ENABLE_INFRA, and the
endpoint is unauthenticated unless KB_MCP_AUTH=azure. Never run the hosted endpoint with
infra on and auth off (see DEPLOY.md § Auth).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from fastmcp import FastMCP

from . import aa_tools, code_tools, infra_tools, kb_tools, refresh, usage

KB_ROOT = Path(os.environ.get("KB_ROOT", Path(__file__).resolve().parent.parent))
# Tools resolve the served tree per-call: self-refresh (refresh.py, D100) may swap it
# to a newer checkout of main while the process runs. Falls back to KB_ROOT until then.
_root = refresh.current_root
ENABLE_INFRA = os.environ.get("KB_MCP_ENABLE_INFRA", "").strip().lower() in ("1", "true", "yes")
ENABLE_PYTHON = os.environ.get("KB_MCP_ENABLE_PYTHON", "").strip().lower() in ("1", "true", "yes")
AUTH = os.environ.get("KB_MCP_AUTH", "").strip().lower()

# claude.ai (web/desktop/mobile) + claude.com + Claude Code loopback. These are the MCP
# *client* redirects FastMCP must allow; the Entra app's own redirect is base_url/auth/callback.
_DEFAULT_REDIRECTS = (
    "https://claude.ai/api/mcp/auth_callback,https://claude.com/api/mcp/auth_callback,"
    "http://localhost/callback,http://127.0.0.1/callback"
)


def _build_auth():
    """Return a FastMCP auth verifier per KB_MCP_AUTH:
      'token' — a shared bearer secret (KB_MCP_STATIC_TOKEN). Callers must send
                `Authorization: Bearer <secret>`. Lets an infra-enabled HTTP endpoint be
                locked down WITHOUT Entra/OAuth — for a trusted server-to-server caller
                (e.g. the password-gated KB chatbot) that can set the header itself.
                NOT usable by claude.ai connectors (they require full OAuth).
      'azure' — Entra OAuth (the claude.ai-connector path).
      unset   — no auth (local/dev only).
    """
    if AUTH == "token":
        from fastmcp.server.auth import StaticTokenVerifier

        token = os.environ.get("KB_MCP_STATIC_TOKEN", "").strip()
        if not token:
            raise SystemExit("KB_MCP_AUTH=token requires KB_MCP_STATIC_TOKEN (a shared secret).")
        return StaticTokenVerifier(tokens={token: {"client_id": "kb-internal", "scopes": ["kb"]}})
    if AUTH != "azure":
        return None
    from fastmcp.server.auth.providers.azure import AzureProvider

    scopes = [s.strip() for s in os.environ.get("KB_MCP_AZURE_SCOPES", "").split(",") if s.strip()]
    if not scopes:
        raise SystemExit("KB_MCP_AUTH=azure requires KB_MCP_AZURE_SCOPES (e.g. api://<client_id>/mcp.access)")
    allowed = [u.strip() for u in os.environ.get("KB_MCP_ALLOWED_REDIRECTS", _DEFAULT_REDIRECTS).split(",") if u.strip()]
    try:
        return AzureProvider(
            client_id=os.environ["AZURE_CLIENT_ID"],
            client_secret=os.environ["AZURE_CLIENT_SECRET"],
            tenant_id=os.environ["AZURE_TENANT_ID"],
            required_scopes=scopes,
            base_url=os.environ["KB_MCP_BASE_URL"].rstrip("/"),
            allowed_client_redirect_uris=allowed,
        )
    except KeyError as e:
        raise SystemExit(f"KB_MCP_AUTH=azure missing required env: {e}")


# Server-level guidance every client sees at initialize (D105): the KB holds OTHER
# organisations' AA frameworks too, and a model that can't tell them apart answers "our
# Nigeria flood trigger" from IFRC's EAP. Tool output enforces the same rule mechanically
# (tagged/grouped search hits, banners on external pages); this is the up-front statement.
INSTRUCTIONS = (
    "Knowledge base of the OCHA Centre for Humanitarian Data's Data Science team. "
    "'Our' / 'the' framework for a country means the OCHA/CERF anticipatory-action framework "
    "under frameworks/ (index: get_index('catalog')). The KB ALSO catalogs other "
    "organisations' frameworks (IFRC, WFP, FAO, START, governments…) under "
    "external-frameworks/ — search hits from there are tagged [EXTERNAL — <org>] and grouped "
    "last, and opening one prepends a banner. Do not answer from those unless the user "
    "explicitly asks about other organisations or a cross-org comparison; if you mention one, "
    "say whose framework it is (e.g. 'IFRC's Nigeria EAP', not 'the Nigeria framework'). "
    "The AA tracker (ds-aa-tracking) is the authoritative record of OCHA's AA portfolio "
    "(D115, D125): for which frameworks exist, their status, versions, triggers, pre-arranged "
    "funding, co-financing, activations, money released and people reached, use the aa_* "
    "tools — start with aa_overview(), which also gives the counting rules. The frameworks/ "
    "pages and catalog.md are a frozen copy from 2026-09-28: use them for design write-ups "
    "and links to analysis code, never for current figures, and never add up their funding "
    "columns."
)

mcp = FastMCP("ds-knowledge-base", instructions=INSTRUCTIONS, auth=_build_auth())


# ---- Usage telemetry middleware (best-effort; no-ops unless KB_USAGE_DB_URL set) -
# One row per tool call → kb_usage.events, so we can see how the KB is actually used and
# feed that back into improving it (scripts/analyze_usage.py + usage-review workflow).
# Captures every access path (chatbot, claude.ai connectors, direct clients) at one hook.
_UsageMiddlewareCls = None  # reused by the standalone AA endpoint (main())
try:
    from fastmcp.server.middleware import Middleware

    def _result_text(result) -> str:
        if result is None:
            return ""
        content = getattr(result, "content", None)
        if content:
            parts = [getattr(c, "text", None) for c in content]
            parts = [p for p in parts if p]
            if parts:
                return "\n".join(parts)
        sc = getattr(result, "structured_content", None)
        if sc is not None:
            try:
                import json as _json
                return _json.dumps(sc, default=str)[:5000]
            except Exception:
                return str(sc)[:5000]
        return ""

    def _client_label(context) -> str | None:
        """Who is calling: the `X-KB-Client` header when the caller sets one (the chatbot
        sends `kb-chatbot/public|private`), else the MCP client's name/version from the
        initialize handshake (claude.ai, Claude Code, …). Lands in `kb_usage.events.session`
        so the digest can split the chatbot from direct connectors (D104)."""
        try:
            from fastmcp.server.dependencies import get_http_headers
            hdr = (get_http_headers().get("x-kb-client") or "").strip()
            if hdr:
                return hdr[:60]
        except Exception:
            pass
        try:
            info = context.fastmcp_context.session.client_params.clientInfo
            return f"{info.name}/{info.version}"[:60]
        except Exception:
            return None

    class _UsageMiddleware(Middleware):
        def __init__(self, session_prefix: str = "") -> None:
            # Marks calls that came in through a secondary endpoint (the standalone AA
            # tracker endpoint logs as "aa-endpoint:<client>") so the digest can split them.
            self.session_prefix = session_prefix

        async def on_call_tool(self, context, call_next):
            import time as _time
            msg = getattr(context, "message", None)
            name = getattr(msg, "name", "?")
            args = getattr(msg, "arguments", None)
            client = _client_label(context)
            if self.session_prefix:
                client = f"{self.session_prefix}{client or '?'}"[:60]
            t0 = _time.perf_counter()
            ok, err, result = True, None, None
            try:
                result = await call_next(context)
                return result
            except Exception as e:  # record the failure, then re-raise unchanged
                ok, err = False, e
                raise
            finally:
                try:
                    txt = _result_text(result)
                except Exception:
                    txt = ""
                usage.record(name, args, ok, txt, (_time.perf_counter() - t0) * 1000, error=err,
                             session=client)

    mcp.add_middleware(_UsageMiddleware())
    _UsageMiddlewareCls = _UsageMiddleware
except Exception as _e:  # never let telemetry wiring break startup
    print(f"[ds-knowledge-base mcp] usage middleware not installed: {_e}", file=sys.stderr)


# ---- KB tools (no credentials) -------------------------------------------------

@mcp.tool
def search_kb(query: str, max_results: int = 20, regex: bool = False) -> str:
    """Search the DS knowledge base markdown for a term and return matching pages
    with line snippets, ranked by match count. Use this first to find the right page,
    then open it with read_kb_page. Set regex=True to search by regular expression.
    Hits under frameworks/ are tagged as OCHA/CERF framework pages and FROZEN (a copy from
    2026-09-28: design write-ups, not current figures — for those use the aa_* tools); hits
    under external-frameworks/ (OTHER organisations' frameworks) are tagged
    [EXTERNAL — <org>] and grouped last — use them only when the question is about other
    orgs."""
    return kb_tools.search_kb(_root(), query, max_results=max_results, regex=regex)


@mcp.tool
def read_kb_page(path: str) -> str:
    """Return the full markdown of one KB page given its repo-relative path
    (e.g. 'frameworks/lac-dry-corridor/2026-04-04.md' or 'infrastructure/databricks.md').
    An external-frameworks/ page (another organisation's framework, not OCHA/CERF) comes
    back with a banner naming the org and OCHA's own framework(s) for that country; a
    frameworks/ page or catalog comes back with a banner saying it is a frozen copy and
    where the current record is (the aa_* tools)."""
    return kb_tools.read_kb_page(_root(), path)


@mcp.tool
def get_index(which: str) -> str:
    """Return a generated orientation index verbatim. `which` is one of:
    'catalog' (the OCHA/CERF framework-version pages — a FROZEN copy from 2026-09-28; for
    current portfolio facts use aa_overview / aa_data / aa_framework instead),
    'catalog-global' (every AA framework incl. other organisations' — only for explicit
    cross-org questions), 'dependency-graph', 'db-schema', 'db-schema-dev',
    'pipeline-registry'. Read these to orient before searching."""
    return kb_tools.get_index(_root(), which)


# ---- Code-navigation tools (no credentials; Claude-Code-style over the repo) ----

@mcp.tool
def glob(pattern: str, max_results: int = 200) -> str:
    """Find files in the repo by glob (e.g. '**/*.py', 'scripts/*.py', '*drought*.md').
    Returns repo-relative paths."""
    return code_tools.glob(_root(), pattern, max_results=max_results)


@mcp.tool
def grep(pattern: str, path: str = "", glob: str = "", ignore_case: bool = True,
         max_results: int = 200) -> str:
    """Regex content search across the repo (ripgrep-style). Optionally scope to a
    subtree (`path`, e.g. 'scripts') and/or filter files by `glob` (e.g. '*.py').
    Returns `relpath:line: text`; open hits with read_file."""
    return code_tools.grep(_root(), pattern, path=path or None, glob=glob or None,
                           ignore_case=ignore_case, max_results=max_results)


@mcp.tool
def read_file(path: str, offset: int = 1, limit: int = 400) -> str:
    """Read any repo file with line numbers, from line `offset` for up to `limit`
    lines (markdown, Python in scripts/, raw/ framework full-text, etc.)."""
    return code_tools.read_file(_root(), path, offset=offset, limit=limit)


@mcp.tool
def list_dir(path: str = ".") -> str:
    """List a directory in the repo."""
    return code_tools.list_dir(_root(), path)


@mcp.tool
def kb_version() -> str:
    """Which version of the KB this server is serving: the git sha of the tree,
    whether runtime self-refresh is on, when it last checked/refreshed, and any
    last error. Use to confirm the served KB is current with main."""
    st = refresh.status()
    sha = st["sha"] or "unstamped deploy tree"
    lines = [f"serving: {sha} (source: {st['source']})",
             f"self-refresh: {'on' if st['enabled'] else 'off'}"]
    if st["last_check"]:
        lines.append(f"last check: {st['last_check']}")
    if st["refreshed_at"]:
        lines.append(f"last refresh: {st['refreshed_at']}")
    if st["last_error"]:
        lines.append(f"last error: {st['last_error']}")
    if st.get("store_sha") or st.get("internal_sha"):
        served = st.get("internal_sha")
        lines.append(f"internal corpus (Drive extracts): serving "
                     f"{served or 'deploy bundle'} (source: {st.get('internal_source')})")
        if st.get("store_sha"):
            lines.append(f"internal store: {st['store_sha']} synced {st.get('store_synced_at')}"
                         + ("" if st["store_sha"] == served else " — rebuild pending"))
    if st.get("pending_sha"):
        lines.append(f"internal corpus push being applied: {st['pending_sha']}")
    return "\n".join(lines)


@mcp.tool
def fetch_repo_file(repo: str, path: str, ref: str = "main") -> str:
    """Follow a KB page's code_ref/source_repo into the ACTUAL code: fetch a file from
    a PUBLIC GitHub repo (default org OCHA-DAP). `repo` is 'owner/name' or just 'name';
    `ref` is a branch/tag/sha (use the page's source_branch if 'main' 404s). Only public
    repos are reachable."""
    return code_tools.fetch_repo_file(repo, path, ref=ref)


# ---- AA tracker tools (no credentials; D125) ------------------------------------
# aa_overview / aa_data / aa_framework / aa_guide read the AA tracker's open files live
# (aa_tools.py). Registered here on both tiers, and served on their own at
# KB_MCP_AA_PREFIX + '/mcp' on the public tier (see main()).

aa_tools.register(mcp)


def _aa_endpoint_server() -> FastMCP:
    """The standalone AA tracker MCP: the same four tools, AA-only instructions, its own
    usage label. Built only when main() serves it."""
    srv = FastMCP("OCHA AA tracker (experimental)", instructions=aa_tools.INSTRUCTIONS,
                  version="0.1-experimental")
    aa_tools.register(srv)
    if _UsageMiddlewareCls is not None:
        try:
            srv.add_middleware(_UsageMiddlewareCls(session_prefix="aa-endpoint:"))
        except Exception as e:  # noqa: BLE001 — telemetry never blocks startup
            print(f"[ds-knowledge-base mcp] AA endpoint usage middleware not installed: {e}",
                  file=sys.stderr)
    return srv


# ---- Read-only infra tools (gated; require DSCI_AZ_* read env) ------------------

if ENABLE_INFRA:

    @mcp.tool
    def run_sql(query: str, stage: str = "prod", row_limit: int = 1000) -> str:
        """Run a read-only SELECT/WITH query against the team Postgres ('prod' or 'dev')
        and return the rows. Non-read queries are rejected; results are row-capped and
        time-bounded. Consult get_index('db-schema') (prod) / get_index('db-schema-dev')
        (dev — e.g. the `aa` CERF-allocation schema lives there) for the schema first."""
        return infra_tools.run_sql(query, stage=stage, row_limit=row_limit)

    @mcp.tool
    def list_blobs(prefix: str, stage: str = "prod", container: str = "projects") -> str:
        """List blob names under a prefix in a container
        ('projects' | 'raster' | 'polygon' | 'global')."""
        return infra_tools.list_blobs(prefix, stage=stage, container=container)

    @mcp.tool
    def read_blob(blob_name: str, stage: str = "prod", container: str = "projects") -> str:
        """Preview a tabular blob (.parquet or .csv): its shape, columns, and first rows."""
        return infra_tools.read_blob(blob_name, stage=stage, container=container)


# ---- Sandboxed Python for analysis (gated; KB_MCP_ENABLE_PYTHON) ---------------

PY_STAFF = os.environ.get("KB_MCP_PY_STAFF", "").strip().lower() in ("1", "true", "yes")
if PY_STAFF:
    # the staff chatbot's Python box (mcp_server/staff/pybox.py): a box that holds no credentials
    if not ENABLE_PYTHON or AUTH != "token":
        raise SystemExit("KB_MCP_PY_STAFF=1 needs KB_MCP_ENABLE_PYTHON=1 and KB_MCP_AUTH=token")
    from .staff import pybox

    pybox.check_environment()

    def run_python(code: str, timeout_s: int = 60) -> str:
        return pybox.run(code, timeout_s=timeout_s)

    run_python.__doc__ = pybox.DOC
    mcp.tool(run_python)
    # the box serves run_python only: no second, stale copy of the KB tools for the chatbot
    import asyncio as _aio

    for _t in _aio.run(mcp.list_tools()):
        if _t.name != "run_python":
            mcp.remove_tool(_t.name)
    mcp.instructions = ("Python for the OCHA Centre for Humanitarian Data's staff assistant: run_python, "
                        "with `from ocha_data import query` for the Centre's endorsed tables. Save charts "
                        "and tables in out/ to get links to them.")

    @mcp.custom_route("/files/{name}", methods=["GET"])
    async def staff_file(request):
        import hmac as _h

        from starlette.responses import JSONResponse as _J
        from starlette.responses import Response as _R

        want = os.environ.get("KB_MCP_STATIC_TOKEN", "").strip()
        got = request.headers.get("authorization", "")
        if not want or not _h.compare_digest(got.encode(), f"Bearer {want}".encode()):
            return _J({"error": "unauthorised"}, status_code=401)
        hit = pybox.file_response(request.path_params.get("name", ""))
        if hit is None:
            return _J({"error": "not found"}, status_code=404)
        data, media = hit
        return _R(data, media_type=media, headers={"X-Content-Type-Options": "nosniff",
                                                    "Cache-Control": "private, max-age=86400"})

elif ENABLE_PYTHON:
    from . import exec_tools

    @mcp.tool
    def run_python(code: str, timeout_s: int = 30) -> str:
        """Execute Python for data analysis in a locked-down sandbox and return its output.

        pandas / numpy and the scientific stack are importable. The sandbox has a scrubbed,
        credential-free environment, an isolated temp working dir, and CPU/memory/process/time
        limits. It has outbound internet access (useful for pulling public reference data) but
        NO credentials, so it cannot reach the team DB/blob/Drive — fetch that with run_sql /
        read_blob first, then pass/recompute it here. Use print() to return results. Each call
        is independent (no variables or files persist between calls)."""
        return exec_tools.run_python(code, timeout_s=timeout_s)


# ---- Internal corpus push route (D104; only under KB_MCP_AUTH=token) ------------
# The private Drive extracts can't be pulled by the box (private repo, no credential, no
# git), so the internal repo's daily drive-sync workflow PUSHES them here. Same shared
# bearer as the MCP endpoint; the body is a .tar.gz whose top level is exactly
# drive/ (+ style-reference/). refresh.apply_internal_store() validates, swaps the
# persistent store atomically and rebuilds the served tree in the background.
#   GET  /internal-sync  → {"store_sha", "store_synced_at", "served_internal_sha", ...}
#   POST /internal-sync  (X-KB-Internal-Sha: <internal repo commit>) → 202 + same JSON
if AUTH == "token" and not PY_STAFF:   # never on the staff Python box (no internal corpus there)
    import asyncio as _asyncio
    import hmac as _hmac
    import tempfile as _tempfile

    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response

    _SYNC_TOKEN = os.environ.get("KB_MCP_STATIC_TOKEN", "").strip()
    _SYNC_MAX_BYTES = int(os.environ.get("KB_INTERNAL_SYNC_MAX_MB", "512")) * 1024 * 1024

    def _sync_authed(request: Request) -> bool:
        h = request.headers.get("authorization", "")
        return h.startswith("Bearer ") and _hmac.compare_digest(h[7:].strip(), _SYNC_TOKEN)

    def _sync_status() -> dict:
        st = refresh.status()
        return {"store": str(refresh.internal_store() or ""), "store_sha": st.get("store_sha"),
                "store_synced_at": st.get("store_synced_at"),
                "served_internal_sha": st.get("internal_sha"),
                "served_internal_source": st.get("internal_source"),
                "pending_sha": st.get("pending_sha"),
                "served_sha": st.get("sha"), "last_error": st.get("last_error")}

    @mcp.custom_route("/internal-sync", methods=["GET", "POST"])
    async def internal_sync(request: Request) -> Response:
        if not _sync_authed(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        if request.method == "GET":
            return JSONResponse(_sync_status())
        if refresh.internal_store() is None:
            return JSONResponse({"error": "KB_INTERNAL_STORE is not configured"}, status_code=409)
        sha = request.headers.get("x-kb-internal-sha", "").strip().lower()
        if not (7 <= len(sha) <= 40 and all(c in "0123456789abcdef" for c in sha)):
            return JSONResponse({"error": "X-KB-Internal-Sha header (git sha) required"}, status_code=400)
        # spool the upload on LOCAL disk — never on the /home share (thousands of small
        # writes there take minutes; the first live push hung that way)
        fd, tmp = _tempfile.mkstemp(prefix="kb-corpus-", suffix=".tgz")
        size = 0
        try:
            with os.fdopen(fd, "wb") as f:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > _SYNC_MAX_BYTES:
                        return JSONResponse({"error": f"body exceeds {_SYNC_MAX_BYTES} bytes"},
                                            status_code=413)
                    f.write(chunk)
            if size == 0:
                return JSONResponse({"error": "empty body"}, status_code=400)
            if refresh.status().get("pending_sha"):
                return JSONResponse({"error": "a push is still being applied — retry shortly",
                                     **_sync_status()}, status_code=409)
            # Validate synchronously (local disk, seconds) so a bad tarball gets a 400 …
            try:
                live = await _asyncio.to_thread(refresh.validate_corpus, Path(tmp), sha)
            except ValueError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        # … then persist + go live in the background: writing to the /home share can take
        # minutes and App Service drops idle responses at ~230 s. Clients poll GET.
        def _apply() -> None:
            try:
                refresh.apply_internal_store(Path(tmp), sha, live=live)
            except Exception as e:
                print(f"[ds-knowledge-base mcp] corpus push @{sha[:8]} failed: {e}",
                      file=sys.stderr, flush=True)
            finally:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        import threading as _threading
        _threading.Thread(target=_apply, daemon=True, name="kb-corpus-apply").start()
        print(f"[ds-knowledge-base mcp] internal corpus pushed: {size} bytes @{sha[:8]} — applying",
              file=sys.stderr, flush=True)
        return JSONResponse({"accepted": sha, **_sync_status()}, status_code=202)


def main() -> None:
    transport = os.environ.get("KB_MCP_TRANSPORT", "stdio").strip().lower()
    refresh.start(KB_ROOT)
    print(f"[ds-knowledge-base mcp] root={KB_ROOT} transport={transport} "
          f"infra={'on' if ENABLE_INFRA else 'off'} "
          f"python={'on' if ENABLE_PYTHON else 'off'} auth={AUTH or 'none'}",
          file=sys.stderr, flush=True)
    if transport in ("streamable-http", "http"):
        # Fail closed by default: never expose the gated read-only infra tools on a public
        # HTTP endpoint without auth. Deliberate, loud opt-out for short-lived insecure
        # testing only (KB_MCP_ALLOW_INSECURE_INFRA) — the endpoint then runs infra tools
        # UNAUTHENTICATED; anyone who reaches the URL can query the DB via the server's creds.
        if (ENABLE_INFRA or ENABLE_PYTHON) and AUTH not in ("azure", "token"):
            if os.environ.get("KB_MCP_ALLOW_INSECURE_INFRA", "").strip().lower() in ("1", "true", "yes"):
                print("WARNING: infra/python tools are exposed on an UNAUTHENTICATED endpoint "
                      "(KB_MCP_ALLOW_INSECURE_INFRA). Short-lived testing only — shut it down after.",
                      file=sys.stderr, flush=True)
            else:
                raise SystemExit(
                    "Refusing to start: KB_MCP_ENABLE_INFRA/KB_MCP_ENABLE_PYTHON is set on an HTTP "
                    "endpoint but KB_MCP_AUTH is not 'azure' or 'token'. Set KB_MCP_AUTH=token + "
                    "KB_MCP_STATIC_TOKEN (shared-secret lockdown), enable Entra auth, unset the "
                    "feature flag, or (insecure test only) KB_MCP_ALLOW_INSECURE_INFRA=1.")
        # DNS-rebinding protection (fastmcp>=3.4.3) rejects any Host header not on the
        # allowlist with 421 — i.e. EVERY request on App Service unless the public hostname
        # is allowed (hit live 2026-07-07). WEBSITE_HOSTNAME is set by App Service;
        # KB_MCP_ALLOWED_HOSTS (comma-separated) adds custom domains. Empty (local dev) →
        # fastmcp's localhost default applies.
        allowed_hosts = [h.strip() for h in os.environ.get("KB_MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
        if os.environ.get("WEBSITE_HOSTNAME"):
            allowed_hosts.append(os.environ["WEBSITE_HOSTNAME"].strip())
        host = os.environ.get("HOST", "0.0.0.0")
        port = int(os.environ.get("PORT", "8000"))
        path = os.environ.get("KB_MCP_PATH", "/mcp")
        host_kw = {"allowed_hosts": allowed_hosts} if allowed_hosts else {}
        mounts = []
        aa_prefix = _aa_endpoint_prefix(path)
        if aa_prefix:
            mounts.append((aa_prefix, _aa_endpoint_server().http_app(path="/mcp", **host_kw), "the AA tracker"))
        staff_prefix = _staff_endpoint_prefix(path, [m[0] for m in mounts])
        if staff_prefix:
            # A staff endpoint that cannot be built (missing or weak tokens, a missing package) is
            # left out, loudly; it must never take the tier it shares a box with down with it.
            try:
                from mcp_server.staff import service as staff_service
                mounts.append((staff_prefix, staff_service.build_server().http_app(path="/mcp", **host_kw),
                               "the staff data endpoint"))
            except (Exception, SystemExit) as e:  # noqa: BLE001
                print(f"[kb-mcp] staff data endpoint NOT served: {e}", file=sys.stderr, flush=True)
        if mounts:
            _serve_mounted(host, port, path, mounts, host_kw)
        else:
            mcp.run(transport="http", show_banner=False, host=host, port=port, path=path,
                    **host_kw)
    else:
        mcp.run(show_banner=False)


def _aa_endpoint_prefix(kb_path: str) -> str:
    """Where the standalone AA tracker endpoint is mounted ('' = not served).

    KB_MCP_AA_PREFIX, default '/aa-tracker' (endpoint '/aa-tracker/mcp'); 'off' disables it.
    Served only on an unauthenticated box (the public tier): the internal tier keeps
    everything behind its token, and its KB endpoint has the aa_* tools anyway."""
    raw = os.environ.get("KB_MCP_AA_PREFIX", "/aa-tracker").strip()
    if raw.lower() in ("", "off", "0", "none", "false"):
        return ""
    if AUTH:
        print(f"[ds-knowledge-base mcp] AA tracker endpoint not served: KB_MCP_AUTH={AUTH} "
              "(the aa_* tools are on the KB endpoint)", file=sys.stderr, flush=True)
        return ""
    prefix = "/" + raw.strip("/")
    if prefix == "/" or kb_path.rstrip("/") == prefix or kb_path.startswith(prefix + "/"):
        raise SystemExit(f"KB_MCP_AA_PREFIX={raw!r} clashes with the KB endpoint {kb_path!r}")
    return prefix


def _staff_endpoint_prefix(kb_path: str, taken: list[str]) -> str:
    """Where the staff data endpoint is mounted ('' = not served): only when KB_MCP_STAFF=1.

    KB_MCP_STAFF_PREFIX, default '/staff' (MCP at '/staff/mcp', API under '/staff/api/').
    It has its own bearer tokens whatever KB_MCP_AUTH is (mcp_server/staff/service.py)."""
    if os.environ.get("KB_MCP_STAFF", "").strip().lower() not in ("1", "true", "yes"):
        return ""
    prefix = "/" + os.environ.get("KB_MCP_STAFF_PREFIX", "/staff").strip().strip("/")
    if prefix == "/" or kb_path.rstrip("/") == prefix or kb_path.startswith(prefix + "/") \
            or any(prefix == t or prefix.startswith(t + "/") or t.startswith(prefix + "/") for t in taken):
        raise SystemExit(f"KB_MCP_STAFF_PREFIX={prefix!r} clashes with another endpoint")
    return prefix


def _serve_mounted(host: str, port: int, kb_path: str, mounts: list[tuple[str, object, str]],
                   host_kw: dict) -> None:
    """Serve the KB endpoint and further FastMCP apps (the AA tracker, the staff data endpoint)
    from one process.

    One Starlette parent: each extra app at its prefix (its endpoint is prefix + '/mcp'), the KB
    app at '/' with everything it already serves (the KB endpoint, custom routes). Each app keeps
    its own auth, Host/Origin guard (same allowlist) and session manager; the parent runs every
    lifespan. The uvicorn settings mirror FastMCP's own run_http_async."""
    import contextlib

    import fastmcp
    import uvicorn
    from starlette.applications import Starlette
    from starlette.routing import Mount

    kb_app = mcp.http_app(path=kb_path, **host_kw)
    apps = [kb_app] + [a for _, a, _ in mounts]

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with contextlib.AsyncExitStack() as stack:
            for a in apps:
                await stack.enter_async_context(a.lifespan(app))
            yield

    app = Starlette(routes=[Mount(p, app=a) for p, a, _ in mounts] + [Mount("/", app=kb_app)],
                    lifespan=lifespan)
    print(f"[ds-knowledge-base mcp] serving KB at {kb_path}"
          + "".join(f", {label} at {p}/mcp" for p, _, label in mounts), file=sys.stderr, flush=True)
    uvicorn.run(app, host=host, port=port, timeout_graceful_shutdown=2, lifespan="on",
                ws="websockets-sansio", log_level=str(fastmcp.settings.log_level).lower())


if __name__ == "__main__":
    main()
