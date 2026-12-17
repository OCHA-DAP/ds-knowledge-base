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
  2. a READ ONLY transaction with statement, lock and idle timeouts, and standard string literals
     pinned on (the gate parses strings the standard way; SET LOCAL: all of it ends with the txn);
  3. a server-side cursor read in batches until max_rows rows or a byte budget (5 MB for the MCP,
     100 MB for the API), whichever comes first; the reply says which stopped it. Batches start at
     20 rows and at most double, so one batch overshoots the budget by little. The statement timeout
     is for the whole query: each FETCH gets only the time left;
  4. at most KB_STAFF_MAX_CONCURRENT queries at once across both doors (default 3).
One value larger than the budget still arrives whole (a cursor returns whole rows), so the statement
timeout is what bounds a single huge value. The connection is the read login from ocha-stratus
(DSCI_AZ_DB_{PROD,DEV}_*), never _WRITE, on an engine that checks a pooled connection before use,
recycles it after 5 minutes and times out connects and dead peers.
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

from .catalog import STAGES, Catalog, load_snapshot
from .sql_gate import GateError, check_query

MCP_MAX_ROWS = 2_000
API_MAX_ROWS = 250_000
MCP_MAX_BYTES = 5 * 1024**2
API_MAX_BYTES = 100 * 1024**2
_CELL_CHARS = 400
_REPLY_CHARS = 60_000
_TIMEOUT_S = int(os.environ.get("KB_STAFF_STATEMENT_TIMEOUT_S", "30"))
_MAX_CONCURRENT = max(1, int(os.environ.get("KB_STAFF_MAX_CONCURRENT", "3")))
_slots = threading.BoundedSemaphore(_MAX_CONCURRENT)
_engines: dict[str, object] = {}
_engines_lock = threading.Lock()

INSTRUCTIONS = (
    "Read-only access to the OCHA Centre for Humanitarian Data's endorsed data tables: storms "
    "(NHC and GDACS/ADAM several times a day, ECMWF daily, the IBTrACS archive weekly: tracks, wind "
    "buffers and exposure), climate statistics per admin unit (ERA5, SEAS5, IMERG), "
    "the frameworks' monitoring series, the CERF and CBPF funding mirrors, "
    "humanitarian plans and people in need, IPC and FEWS NET food security, and population. "
    "Start with data_catalog to find a table, describe_table for its columns, then query with "
    "one SELECT that names every table as schema.table. Only catalogued tables can be read; "
    "a refused query says why. Each table lives on one stage (prod or dev): pass that stage."
)


class Busy(RuntimeError):
    pass


class QueryTimeout(RuntimeError):
    pass


def _catalog() -> Catalog:
    return Catalog.load()


def _engine(stage: str):
    with _engines_lock:
        if stage not in _engines:
            import ocha_stratus as stratus
            import sqlalchemy as sa

            base = stratus.get_engine(stage=stage)   # read login (write=False): only its URL is used
            _engines[stage] = sa.create_engine(
                base.url, pool_pre_ping=True, pool_recycle=300, pool_size=_MAX_CONCURRENT, max_overflow=0,
                connect_args={"connect_timeout": 10, "keepalives": 1, "keepalives_idle": 30,
                              "keepalives_interval": 10, "keepalives_count": 3,
                              "application_name": "kb-staff-data"})
            base.dispose()
        return _engines[stage]


def _size(v) -> int:
    if v is None:
        return 1
    if isinstance(v, (str, bytes, bytearray, memoryview)):
        return len(v)
    if isinstance(v, (dict, list)):
        return len(json.dumps(v, default=str))
    return 16


def run_query(sql: str, stage: str, max_rows: int, cap: int, max_bytes: int = MCP_MAX_BYTES):
    """Gate, then run. Returns (columns, rows, stopped, relations), where `stopped` is None (all
    rows), "rows" (more than max_rows) or "size" (the byte budget ran out). Raises GateError / Busy."""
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
            cur.execute("SET LOCAL standard_conforming_strings = on")
            cur.close()
            named = raw.cursor(name=f"staffq_{threading.get_ident()}_{time.monotonic_ns()}")
            deadline = time.monotonic() + _TIMEOUT_S
            ctl = raw.cursor()
            named.execute(sql)              # no parameters: psycopg2 does no % interpolation
            rows, total, batch, stopped = [], 0, 20, None
            while stopped is None:
                want = min(batch, max_rows + 1 - len(rows))
                if want <= 0:
                    break
                left = deadline - time.monotonic()
                if left <= 0.05:
                    raise QueryTimeout(f"the query passed the {_TIMEOUT_S}-second limit")
                ctl.execute(f"SET LOCAL statement_timeout = '{max(1, int(left * 1000))}ms'")
                got = named.fetchmany(want)
                if not got:
                    break
                for r in got:
                    sz = sum(_size(v) for v in r)
                    if total + sz > max_bytes:
                        stopped = "size"
                        break
                    rows.append(r)
                    total += sz
                # next batch: at most double, and no more than the budget left holds at the average row
                avg = total / max(1, len(rows))
                batch = int(max(1, min(2 * batch, 2_000, (max_bytes - total) / max(1.0, avg))))
            cols = [d[0] for d in (named.description or [])]
            named.close()
            ctl.close()
        finally:
            try:
                raw.rollback()
            except Exception:  # noqa: BLE001 — a broken connection: keep the query's own error
                pass
            try:
                raw.close()
            except Exception:  # noqa: BLE001
                pass
    finally:
        _slots.release()
    if stopped is None and len(rows) > max_rows:
        stopped = "rows"
    return cols, rows[:max_rows], stopped, used


def _jsonable(v):
    """A value in plain JSON terms, all the way down: dates as ISO text, Decimal as float."""
    if isinstance(v, float) and not math.isfinite(v):
        return None   # JSON has no NaN or infinity
    if v is None or isinstance(v, (str, bool, int, float)):
        return v
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if hasattr(v, "as_tuple"):   # Decimal
        return float(v)
    if isinstance(v, memoryview):
        return v.tobytes().hex()
    return str(v)


def _text(v) -> str:
    """One cell as text (CSV, the MCP reply): arrays and objects as JSON."""
    if v is None:
        return ""
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(_jsonable(v))
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _cell(v) -> str:
    s = _text(v)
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
        out.append(f"Group: {g.label}. {g.about}" + (f" Licence: {g.licence}" if g.licence else ""))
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
        cols, rows, stopped, used = run_query(sql, stage, max_rows, MCP_MAX_ROWS, MCP_MAX_BYTES)
    except (GateError, Busy) as e:
        return f"Refused: {e}"
    except QueryTimeout as e:
        return f"Query failed: {e}; narrow it (a country, a date range) or aggregate in SQL"
    except Exception as e:  # noqa: BLE001 — the DB's own error, for the model to fix its SQL
        if getattr(e, "pgcode", None) == "57014":   # the server's statement timeout, inside a FETCH
            return (f"Query failed: the query passed the {_TIMEOUT_S}-second limit; narrow it "
                    "(a country, a date range) or aggregate in SQL")
        msg = str(getattr(e, "pgerror", None) or e).strip().splitlines()[0][:400]
        return f"Query failed: {type(e).__name__}: {msg}"
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(v) for v in r])
    body = buf.getvalue().rstrip("\n")
    more = {None: "", "rows": f"; more exist, capped at {len(rows)}",
            "size": f"; stopped at {len(rows)} rows because the result passed {MCP_MAX_BYTES // 1024**2} MB: "
                    "select fewer columns, aggregate, or simplify geometry (ST_AsGeoJSON(ST_Simplify(geom, 0.01)))"}[stopped]
    note = f"({len(rows)} rows{more}; from {', '.join(used) or 'no table'})"
    if len(body) > _REPLY_CHARS:
        body = body[:_REPLY_CHARS] + "\n… [reply cut: ask for fewer rows or columns, or aggregate]"
    return body + "\n" + note


# ---- HTTP API for the staff Python box ----------------------------------------------------------
def _api_token_ok(request) -> bool:
    want = os.environ.get("KB_MCP_STAFF_API_TOKEN", "").strip()
    got = request.headers.get("authorization", "")
    return bool(want) and hmac.compare_digest(got.encode(), f"Bearer {want}".encode())


def _unique(cols: list[str]) -> list[str]:
    """count, count → count, count_2: a DataFrame needs distinct column names."""
    out, used = [], set()
    for c in cols:
        name, n = c, 1
        while name in used:
            n += 1
            name = f"{c}_{n}"
        used.add(name)
        out.append(name)
    return out


def _plain(v):
    """A value pyarrow can write: JSON for arrays/objects, float for Decimal, str for the rest."""
    if v is None or isinstance(v, (str, bytes, int, float, bool)) or hasattr(v, "isoformat"):
        return v
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(_jsonable(v))
    if isinstance(v, memoryview):
        return bytes(v)
    if hasattr(v, "as_tuple"):   # Decimal
        return float(v)
    return str(v)


def _parquet(cols: list[str], rows: list[tuple]) -> bytes:
    import pandas as pd

    df = pd.DataFrame.from_records(rows, columns=_unique(cols))
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].map(_plain)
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
            cols, rows, stopped, used = await anyio.to_thread.run_sync(
                run_query, sql, stage, max_rows, API_MAX_ROWS, API_MAX_BYTES)
        except GateError as e:
            return JSONResponse({"error": f"refused: {e}"}, status_code=403)
        except Busy as e:
            return JSONResponse({"error": str(e)}, status_code=503)
        except QueryTimeout as e:
            return JSONResponse({"error": f"{e}; narrow it or aggregate in SQL"}, status_code=504)
        except Exception as e:  # noqa: BLE001
            if getattr(e, "pgcode", None) == "57014":   # the server's statement timeout, inside a FETCH
                return JSONResponse({"error": f"the query passed the {_TIMEOUT_S}-second limit; narrow it or "
                                              "aggregate in SQL"}, status_code=504)
            msg = str(getattr(e, "pgerror", None) or e).strip().splitlines()[0][:400]
            return JSONResponse({"error": f"query failed: {type(e).__name__}: {msg}"}, status_code=400)
        headers = {"X-Rows": str(len(rows)), "X-Capped": stopped or "0",
                   "X-Relations": ",".join(used)}
        if fmt == "parquet":
            try:
                data = await anyio.to_thread.run_sync(_parquet, cols, rows)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": f"could not package the result: {type(e).__name__}: {str(e)[:300]}"},
                                    status_code=500)
            return Response(data, media_type="application/vnd.apache.parquet", headers=headers)
        if fmt == "csv":
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(cols)
            w.writerows([[_text(v) for v in r] for r in rows])
            return Response(buf.getvalue(), media_type="text/csv", headers=headers)
        return JSONResponse({"columns": cols, "rows": [[_jsonable(v) for v in r] for r in rows],
                             "stopped": stopped, "relations": used}, headers=headers)


def build_server():
    """The staff FastMCP app, with its own bearers: KB_MCP_STAFF_TOKEN (the chatbot) and, if set,
    KB_MCP_STAFF_PARTNER_TOKEN (an outside partner: same tools and tables, removable on its own)."""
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
    tokens = {token: {"client_id": "kb-staff", "scopes": ["staff"]}}
    partner = os.environ.get("KB_MCP_STAFF_PARTNER_TOKEN", "").strip()
    if partner:
        others = (token, api, os.environ.get("KB_MCP_STATIC_TOKEN", "").strip())
        if len(partner) < 32 or any(o and hmac.compare_digest(partner, o) for o in others):
            # a bad partner key must not take the chatbot's endpoint down: leave the partner out
            print("staff: KB_MCP_STAFF_PARTNER_TOKEN ignored (under 32 chars, or the same as another token)", file=sys.stderr)
        else:
            tokens[partner] = {"client_id": "kb-staff-partner", "scopes": ["staff"]}
    Catalog.load()   # fail at start, not on the first question, if the catalogue is malformed
    srv = FastMCP("OCHA CHD data (staff)", instructions=INSTRUCTIONS,
                  auth=StaticTokenVerifier(tokens=tokens))
    register(srv)
    return srv
