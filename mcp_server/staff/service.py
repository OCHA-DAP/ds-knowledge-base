"""The staff data endpoint: read-only, catalogue-bounded access to the team's endorsed tables.

Mounted by server.py when KB_MCP_STAFF=1 (at KB_MCP_STAFF_PREFIX, default /staff):

    <prefix>/mcp           MCP endpoint for the staff chatbot   Bearer KB_MCP_STAFF_TOKEN
    <prefix>/api/query     POST {sql, stage, max_rows, format}  Bearer KB_MCP_STAFF_API_TOKEN
    <prefix>/api/catalog   GET                                  Bearer KB_MCP_STAFF_API_TOKEN

The API is for the staff Python box, whose code (written by the model on a user's behalf) fetches
data with it. That box holds the API token and nothing else of ours, so the token must be treated
as known to every chatbot user: it reaches exactly what the MCP endpoint reaches, and every cap is
enforced here, never by the caller.

What bounds a query, in order:
  1. sql_gate.check_query: one plain SELECT over catalogued relations, allow-listed functions only;
  2. a READ ONLY transaction with statement, lock and idle timeouts (SET LOCAL: they end with it);
  3. a server-side cursor read to at most max_rows + 1 rows, each cell capped for the MCP reply;
  4. at most KB_STAFF_MAX_CONCURRENT queries at once across both doors (default 3).
The connection is the read login from ocha-stratus (DSCI_AZ_DB_{PROD,DEV}_*), never _WRITE.
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import os
import threading
import time
from pathlib import Path

from .catalog import STAGES, Catalog, load_snapshot
from .sql_gate import GateError, check_query

MCP_MAX_ROWS = 2_000
API_MAX_ROWS = 250_000
_CELL_CHARS = 400
_REPLY_CHARS = 60_000
_TIMEOUT_S = int(os.environ.get("KB_STAFF_STATEMENT_TIMEOUT_S", "30"))
_MAX_CONCURRENT = max(1, int(os.environ.get("KB_STAFF_MAX_CONCURRENT", "3")))
_slots = threading.BoundedSemaphore(_MAX_CONCURRENT)
_engines: dict[str, object] = {}
_engines_lock = threading.Lock()

INSTRUCTIONS = (
    "Read-only access to the OCHA Centre for Humanitarian Data's endorsed data tables: storms "
    "(NHC, IBTrACS, ECMWF, GDACS/ADAM tracks, wind buffers and exposure, refreshed several times a day), "
    "climate statistics per admin unit (ERA5, SEAS5, IMERG), the CERF and CBPF funding mirrors, "
    "humanitarian plans and people in need, IPC and FEWS NET food security, and population. "
    "Start with data_catalog to find a table, describe_table for its columns, then query with "
    "one SELECT that names every table as schema.table. Only catalogued tables can be read; "
    "a refused query says why. Each table lives on one stage (prod or dev): pass that stage."
)


class Busy(RuntimeError):
    pass


def _catalog() -> Catalog:
    return Catalog.load()


def _engine(stage: str):
    with _engines_lock:
        if stage not in _engines:
            import ocha_stratus as stratus
            _engines[stage] = stratus.get_engine(stage=stage)   # read login (write=False)
        return _engines[stage]


def run_query(sql: str, stage: str, max_rows: int, cap: int) -> tuple[list[str], list[tuple], bool, list[str]]:
    """Gate, then run. Returns (columns, rows, capped, relations). Raises GateError / Busy."""
    if stage not in STAGES:
        raise GateError("stage must be 'prod' or 'dev'")
    used = check_query(sql, _catalog().allowed_for(stage))
    max_rows = max(1, min(int(max_rows), cap))
    if not _slots.acquire(timeout=20):
        raise Busy("the data service is busy with other queries; try again in a moment")
    try:
        raw = _engine(stage).raw_connection()
        try:
            cur = raw.cursor()
            # first statement of the transaction: everything after it is read-only
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(f"SET LOCAL statement_timeout = '{_TIMEOUT_S}s'")
            cur.execute("SET LOCAL lock_timeout = '5s'")
            cur.execute("SET LOCAL idle_in_transaction_session_timeout = '60s'")
            cur.close()
            named = raw.cursor(name=f"staffq_{threading.get_ident()}_{time.monotonic_ns()}")
            named.itersize = 2_000
            named.execute(sql)              # no parameters: psycopg2 does no % interpolation
            rows = named.fetchmany(max_rows + 1)
            cols = [d[0] for d in (named.description or [])]
            named.close()
        finally:
            try:
                raw.rollback()
            finally:
                raw.close()
    finally:
        _slots.release()
    capped = len(rows) > max_rows
    return cols, rows[:max_rows], capped, used


def _cell(v) -> str:
    if v is None:
        return ""
    s = v.isoformat() if hasattr(v, "isoformat") else str(v)
    return s if len(s) <= _CELL_CHARS else s[:_CELL_CHARS] + "…"


# ---- MCP tools -----------------------------------------------------------------------------------
def data_catalog(search: str = "") -> str:
    """List the readable tables, grouped by source, with what each group holds. `search` filters
    groups and tables by a word (e.g. 'storm', 'cbpf', 'rainfall', 'ipc')."""
    cat = _catalog()
    kb_root = Path(os.environ.get("KB_ROOT", Path(__file__).resolve().parents[2]))
    rows = {s: load_snapshot(kb_root, s).get("relations", {}) for s in STAGES}
    q = (search or "").strip().lower()
    out = []
    for g in cat.groups:
        text = " ".join([g.id, g.label, g.about, *g.tables]).lower()
        if q and q not in text:
            continue
        out.append(f"## {g.label}  [stage: {g.stage}]")
        out.append(g.about)
        if g.licence:
            out.append(f"Licence/credit: {g.licence}")
        if g.page:
            out.append(f"Method and pipeline: KB page {g.page}")
        tabs = []
        for t in g.tables:
            n = (rows[g.stage].get(t) or {}).get("rows")
            tabs.append(f"{t} (~{n:,} rows)" if isinstance(n, (int, float)) and n >= 0 else t)
        out.append("Tables: " + ", ".join(tabs))
        out.append("")
    if not out:
        return f"No group or table matches {search!r}. Call data_catalog() with no search to see all."
    return "\n".join(out).strip()


def describe_table(table: str, stage: str = "") -> str:
    """Columns (name, type), key, row estimate and notes of one readable table, as schema.table."""
    cat = _catalog()
    table = (table or "").strip()
    stages = [s for s in STAGES if table in cat.allowed[s]]
    if stage:
        if stage not in STAGES:
            return "stage must be 'prod' or 'dev'."
        stages = [s for s in stages if s == stage]
    if not stages:
        return f"{table} is not in the data catalogue{' for ' + stage if stage else ''}; see data_catalog."
    kb_root = Path(os.environ.get("KB_ROOT", Path(__file__).resolve().parents[2]))
    out = []
    for s in stages:
        snap = load_snapshot(kb_root, s)
        r = snap.get("relations", {}).get(table) or {}
        g = cat.group_of[(s, table)]
        out.append(f"# {table}  [stage: {s}; {r.get('kind', 'table')}; ~{r.get('rows', '?')} rows; "
                   f"columns as of {snap.get('introspected') or 'unknown'}]")
        if r.get("comment"):
            out.append(r["comment"])
        out.append(f"Group: {g.label}. {g.about}")
        if r.get("pk"):
            out.append("Key: " + ", ".join(r["pk"]))
        for c in r.get("columns") or []:
            out.append(f"- {c[0]} {c[1]}" + ("" if (len(c) < 3 or c[2]) else " NOT NULL"))
        out.append("")
    return "\n".join(out).strip()


def query(sql: str, stage: str = "prod", max_rows: int = 200) -> str:
    """Run ONE read-only SELECT on `stage` ('prod' or 'dev'); every table named as schema.table and
    in the catalogue. Returns CSV (header + rows), at most `max_rows` (cap 2000); long cells are
    cut. Aggregate in SQL rather than pulling raw rows; use ST_AsGeoJSON / ST_AsText for geometry."""
    try:
        cols, rows, capped, used = run_query(sql, stage, max_rows, MCP_MAX_ROWS)
    except (GateError, Busy) as e:
        return f"Refused: {e}"
    except Exception as e:  # noqa: BLE001 — the DB's own error, for the model to fix its SQL
        msg = str(getattr(e, "pgerror", None) or e).strip().splitlines()[0][:400]
        return f"Query failed: {type(e).__name__}: {msg}"
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(v) for v in r])
    body = buf.getvalue().rstrip("\n")
    note = f"({len(rows)} rows{'; more exist, capped at ' + str(len(rows)) if capped else ''}; from {', '.join(used) or 'no table'})"
    if len(body) > _REPLY_CHARS:
        body = body[:_REPLY_CHARS] + "\n… [reply cut: ask for fewer rows or columns, or aggregate]"
    return body + "\n" + note


# ---- HTTP API for the staff Python box ----------------------------------------------------------
def _api_token_ok(request) -> bool:
    want = os.environ.get("KB_MCP_STAFF_API_TOKEN", "").strip()
    got = request.headers.get("authorization", "")
    return bool(want) and hmac.compare_digest(got.encode(), f"Bearer {want}".encode())


def _parquet(cols: list[str], rows: list[tuple]) -> bytes:
    import pandas as pd

    df = pd.DataFrame.from_records(rows, columns=cols)
    for c in df.columns:   # Decimal, UUID, geometry hex… → plain types pyarrow can write
        if df[c].dtype == object:
            sample = next((v for v in df[c] if v is not None), None)
            if sample is not None and not isinstance(sample, (str, bytes, int, float, bool)) \
                    and not hasattr(sample, "isoformat"):
                df[c] = df[c].map(lambda v: None if v is None else (float(v) if hasattr(v, "as_tuple") else str(v)))
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    return buf.getvalue()


def register(srv) -> None:
    """Add the tools and the API routes to a FastMCP server."""
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response

    srv.tool(data_catalog)
    srv.tool(describe_table)
    srv.tool(query)

    @srv.custom_route("/api/catalog", methods=["GET"])
    async def api_catalog(request: Request):
        if not _api_token_ok(request):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        cat = _catalog()
        return JSONResponse({"groups": [{"id": g.id, "stage": g.stage, "label": g.label, "about": g.about,
                                         "licence": g.licence, "page": g.page, "tables": g.tables}
                                        for g in cat.groups]})

    @srv.custom_route("/api/query", methods=["POST"])
    async def api_query(request: Request):
        import anyio

        if not _api_token_ok(request):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        try:
            body = json.loads((await request.body())[:200_000] or b"{}")
            sql, stage = body["sql"], body.get("stage", "prod")
            max_rows = int(body.get("max_rows", 50_000))
            fmt = body.get("format", "parquet")
            if fmt not in ("parquet", "csv", "json"):
                raise ValueError("format must be parquet, csv or json")
        except (ValueError, KeyError, TypeError) as e:
            return JSONResponse({"error": f"bad request: {e}"}, status_code=400)
        try:
            cols, rows, capped, used = await anyio.to_thread.run_sync(
                run_query, sql, stage, max_rows, API_MAX_ROWS)
        except GateError as e:
            return JSONResponse({"error": f"refused: {e}"}, status_code=403)
        except Busy as e:
            return JSONResponse({"error": str(e)}, status_code=503)
        except Exception as e:  # noqa: BLE001
            msg = str(getattr(e, "pgerror", None) or e).strip().splitlines()[0][:400]
            return JSONResponse({"error": f"query failed: {type(e).__name__}: {msg}"}, status_code=400)
        headers = {"X-Rows": str(len(rows)), "X-Capped": "1" if capped else "0",
                   "X-Relations": ",".join(used)}
        if fmt == "parquet":
            data = await anyio.to_thread.run_sync(_parquet, cols, rows)
            return Response(data, media_type="application/vnd.apache.parquet", headers=headers)
        if fmt == "csv":
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(cols)
            w.writerows([[("" if v is None else (v.isoformat() if hasattr(v, "isoformat") else v)) for v in r]
                         for r in rows])
            return Response(buf.getvalue(), media_type="text/csv", headers=headers)
        return JSONResponse({"columns": cols, "rows": [[_cell(v) for v in r] for r in rows],
                             "capped": capped, "relations": used}, headers=headers)


def build_server():
    """The staff FastMCP app, with its own bearer (KB_MCP_STAFF_TOKEN)."""
    from fastmcp import FastMCP
    from fastmcp.server.auth import StaticTokenVerifier

    token = os.environ.get("KB_MCP_STAFF_TOKEN", "").strip()
    api = os.environ.get("KB_MCP_STAFF_API_TOKEN", "").strip()
    if len(token) < 32 or len(api) < 32:
        raise SystemExit("KB_MCP_STAFF=1 needs KB_MCP_STAFF_TOKEN and KB_MCP_STAFF_API_TOKEN (32+ chars each).")
    if hmac.compare_digest(token, api):
        raise SystemExit("KB_MCP_STAFF_TOKEN and KB_MCP_STAFF_API_TOKEN must differ.")
    for other in ("KB_MCP_STATIC_TOKEN",):
        o = os.environ.get(other, "").strip()
        if o and (hmac.compare_digest(o, token) or hmac.compare_digest(o, api)):
            raise SystemExit(f"the staff tokens must differ from {other}.")
    Catalog.load()   # fail at start, not on the first question, if the catalogue is malformed
    srv = FastMCP("OCHA CHD data (staff)", instructions=INSTRUCTIONS,
                  auth=StaticTokenVerifier(tokens={token: {"client_id": "kb-staff", "scopes": ["staff"]}}))
    register(srv)
    return srv
