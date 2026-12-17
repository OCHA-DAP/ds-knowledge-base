"""End-to-end tests of the staff data service on a throwaway Postgres (pgserver).

    python -m pytest mcp_server/staff/test_service_pg.py -q

Checks each layer on its own: the gate, the read-only transaction (with the gate bypassed), the
statement timeout, the row cap, the API tokens and the MCP bearer.
"""
import io
import secrets
import shutil
import tempfile

import pytest

pgserver = pytest.importorskip("pgserver")
sqlalchemy = pytest.importorskip("sqlalchemy")

from mcp_server.staff import service  # noqa: E402


@pytest.fixture(scope="module")
def engine():
    d = tempfile.mkdtemp(prefix="staffpg-")
    srv = pgserver.get_server(d, cleanup_mode="stop")
    uri = srv.get_uri().replace("postgresql://", "postgresql+psycopg2://")
    eng = sqlalchemy.create_engine(uri)
    with eng.begin() as c:
        for stmt in [
            "create schema if not exists storms", "create schema if not exists aa",
            "create table storms.nhc_storms (atcf_id text primary key, name text, season int)",
            "insert into storms.nhc_storms select 'AL' || g, 'storm ' || g, 2000 + mod(g, 26) from generate_series(1, 3000) g",
            "create table public.qa (secret text)", "insert into public.qa values ('do not read')",
            "create table aa.cerf_allocation (application_code text, amount numeric)",
            "insert into aa.cerf_allocation values ('26-RR-TCD-1', 1234.56)",
            "create sequence storms.s",
        ]:
            c.exec_driver_sql(stmt)
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def use_engine(engine, monkeypatch):
    monkeypatch.setattr(service, "_engine", lambda stage: engine)


def test_allowed_query(engine):
    out = service.query("select count(*) n from storms.nhc_storms", "prod")
    assert out.splitlines()[:2] == ["n", "3000"], out


def test_percent_sign_is_not_a_placeholder():
    out = service.query("select count(*) n from storms.nhc_storms where atcf_id like 'AL1%'", "prod")
    assert out.splitlines()[:2] == ["n", "1111"], out


def test_numeric_and_dev_stage():
    out = service.query("select application_code, amount from aa.cerf_allocation", "dev")
    assert "26-RR-TCD-1,1234.56" in out, out


def test_wrong_stage_is_refused():
    assert service.query("select * from storms.nhc_storms", "dev").startswith("Refused:")


@pytest.mark.parametrize("sql", [
    "select * from public.qa",
    "select * from pg_catalog.pg_stats",
    "select query_to_xml('select * from public.qa', true, true, '')",
    "with x as (select * from public.qa) select * from x",
])
def test_refused_never_reaches_db(sql):
    out = service.query(sql, "prod")
    assert out.startswith("Refused:") and "do not read" not in out, out


def test_row_cap():
    out = service.query("select atcf_id from storms.nhc_storms order by 1", "prod", max_rows=10)
    lines = out.splitlines()
    assert len(lines) == 12 and "capped at 10" in lines[-1], out


def test_layers_behind_the_gate_refuse_writes(monkeypatch):
    """With the gate switched off, the cursor and the read-only transaction still stop writes."""
    monkeypatch.setattr(service, "check_query", lambda sql, allowed: ["storms.nhc_storms"])
    for sql in ["insert into storms.nhc_storms values ('X', 'x', 1) returning 1",
                "with d as (delete from storms.nhc_storms returning 1) select * from d"]:
        out = service.query(sql, "prod")
        assert out.startswith("Query failed"), out
    out = service.query("select nextval('storms.s')", "prod")     # a write that is a SELECT
    assert "read-only transaction" in out, out
    assert service.query("select count(*) n from storms.nhc_storms", "prod").splitlines()[1] == "3000"


def test_statement_timeout(monkeypatch):
    monkeypatch.setattr(service, "_TIMEOUT_S", 1)
    out = service.query("select count(*) from generate_series(1, 10000000000)", "prod")
    assert "1-second limit" in out, out


def test_timeout_does_not_leak_into_the_next_query(monkeypatch):
    monkeypatch.setattr(service, "_TIMEOUT_S", 1)
    service.query("select count(*) from generate_series(1, 10000000000)", "prod")
    monkeypatch.setattr(service, "_TIMEOUT_S", 30)
    assert service.query("select 1 x", "prod").splitlines()[:2] == ["x", "1"]


def test_time_limit_covers_the_whole_query_not_each_batch(monkeypatch):
    """Each FETCH is its own statement: the limit must be the time left, not a fresh 30 s each."""
    monkeypatch.setattr(service, "_TIMEOUT_S", 2)
    monkeypatch.setattr(service, "check_query", lambda sql, allowed: ["storms.nhc_storms"])  # pg_sleep
    t0 = __import__("time").monotonic()
    out = service.query("select pg_sleep(0.01), g from generate_series(1, 2000) g", "prod", max_rows=2000)
    took = __import__("time").monotonic() - t0
    assert "2-second limit" in out and took < 6, (took, out[-200:])


def test_a_bad_query_reports_the_database_error():
    out = service.query("select no_such_column from storms.nhc_storms", "prod")
    assert out.startswith("Query failed: UndefinedColumn"), out


def test_json_values_come_back_as_json():
    out = service.query("select jsonb_build_object('a', 1, 'b', null) j, array_agg(season order by season) s "
                        "from storms.nhc_storms where atcf_id in ('AL1', 'AL2')", "prod")
    assert '"{""a"": 1, ""b"": null}"' in out and '"[2001, 2002]"' in out, out


def test_byte_budget_stops_a_large_result(monkeypatch):
    monkeypatch.setattr(service, "MCP_MAX_BYTES", 20_000)
    out = service.query("select atcf_id, name from storms.nhc_storms order by 1", "prod", max_rows=2000)
    last = out.splitlines()[-1]
    assert "because the result passed" in last and "simplify geometry" in last, last
    assert len(out.splitlines()) < 1500


def test_string_literals_are_read_the_standard_way(engine):
    """The gate parses strings the standard way; the session must too, whatever the server default."""
    with engine.begin() as c:
        c.exec_driver_sql("alter database postgres set standard_conforming_strings = off")
    engine.dispose()
    try:
        out = service.query("select 'a\\' x", "prod")    # one backslash inside a standard literal
        assert out.splitlines()[:2] == ["x", "a\\"], out
    finally:
        with engine.begin() as c:
            c.exec_driver_sql("alter database postgres reset standard_conforming_strings")
        engine.dispose()


def test_describe_and_catalog():
    d = service.describe_table("storms.nhc_storms")
    assert "stage: prod" in d and "atcf_id" in d, d
    assert "not in the data catalogue" in service.describe_table("public.qa")
    c = service.data_catalog("cbpf")
    assert "CBPF public API" in c and "cbpf.mirror_run" in c, c


# ---- HTTP: tokens and the API ---------------------------------------------------------------
@pytest.fixture()
def client(monkeypatch):
    from starlette.testclient import TestClient

    tok, api = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv("KB_MCP_STAFF_TOKEN", tok)
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", api)
    app = service.build_server().http_app(path="/mcp")
    with TestClient(app) as c:
        yield c, tok, api


def test_api_needs_its_token(client):
    c, tok, api = client
    body = {"sql": "select 1", "stage": "prod"}
    assert c.post("/api/query", json=body).status_code == 401
    assert c.post("/api/query", json=body, headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    assert c.get("/api/catalog").status_code == 401


def test_api_parquet_and_refusal(client):
    import pandas as pd

    c, tok, api = client
    h = {"Authorization": f"Bearer {api}"}
    r = c.post("/api/query", json={"sql": "select atcf_id, season from storms.nhc_storms", "stage": "prod"}, headers=h)
    assert r.status_code == 200, r.text
    df = pd.read_parquet(io.BytesIO(r.content))
    assert len(df) == 3000 and r.headers["x-relations"] == "storms.nhc_storms"
    r = c.post("/api/query", json={"sql": "select * from public.qa", "stage": "prod"}, headers=h)
    assert r.status_code == 403 and "do not read" not in r.text
    r = c.post("/api/query", json={"sql": "select amount from aa.cerf_allocation", "stage": "dev", "format": "json"}, headers=h)
    assert r.json()["rows"] == [[1234.56]], r.text
    # two result columns with one name, and JSON values: a DataFrame, not an HTTP 500
    r = c.post("/api/query", json={"sql": "select count(*), count(*), jsonb_build_object('a', 1) j, "
                                          "array_agg(season) s from storms.nhc_storms", "stage": "prod"}, headers=h)
    assert r.status_code == 200, r.text
    df = pd.read_parquet(io.BytesIO(r.content))
    assert list(df.columns) == ["count", "count_2", "j", "s"] and df.loc[0, "j"] == '{"a": 1}', df
    # arrays of dates and numerics in the JSON and CSV formats
    q = {"sql": "select array_agg(current_date) d, array_agg(1.5::numeric) n from storms.nhc_storms where atcf_id = 'AL1'",
         "stage": "prod"}
    r = c.post("/api/query", json={**q, "format": "json"}, headers=h)
    assert r.status_code == 200 and r.json()["rows"][0][1] == [1.5], r.text
    r = c.post("/api/query", json={"sql": "select 'NaN'::float8 x, 'Infinity'::float8 y", "stage": "prod",
                                   "format": "json"}, headers=h)
    assert r.status_code == 200 and r.json()["rows"] == [[None, None]], r.text
    r = c.post("/api/query", json={**q, "format": "csv"}, headers=h)
    assert r.status_code == 200 and ",[1.5]" in r.text and "Decimal" not in r.text and "datetime" not in r.text, r.text


def test_mcp_endpoint_needs_the_staff_bearer(client):
    c, tok, api = client
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    hdr = {"Accept": "application/json, text/event-stream"}
    assert c.post("/mcp", json=init, headers=hdr).status_code == 401
    assert c.post("/mcp", json=init, headers={**hdr, "Authorization": f"Bearer {api}"}).status_code == 401
    assert c.post("/mcp", json=init, headers={**hdr, "Authorization": f"Bearer {tok}"}).status_code == 200


def test_build_refuses_weak_or_shared_tokens(monkeypatch):
    t = secrets.token_urlsafe(32)
    monkeypatch.setenv("KB_MCP_STAFF_TOKEN", t)
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", t)
    with pytest.raises(SystemExit):
        service.build_server()
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", "short")
    with pytest.raises(SystemExit):
        service.build_server()
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", secrets.token_urlsafe(32))
    monkeypatch.setenv("KB_MCP_STATIC_TOKEN", t)
    with pytest.raises(SystemExit):
        service.build_server()


def _status(app, path, bearer):
    from starlette.testclient import TestClient

    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    with TestClient(app) as c:
        return c.post(path, json=init, headers={"Accept": "application/json, text/event-stream",
                                                "Authorization": f"Bearer {bearer}"}).status_code


def test_partner_key_is_separate_and_removable(monkeypatch):
    tok, api, partner = (secrets.token_urlsafe(32) for _ in range(3))
    monkeypatch.setenv("KB_MCP_STAFF_TOKEN", tok)
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", api)

    def status(path, bearer):
        return _status(service.build_server().http_app(path="/mcp"), path, bearer)

    assert status("/mcp", partner) == 401                      # not set: no access
    monkeypatch.setenv("KB_MCP_STAFF_PARTNER_TOKEN", partner)
    assert status("/mcp", partner) == 200 and status("/mcp", tok) == 200
    assert status("/api/query", partner) == 401                # the Python box's API stays its own
    monkeypatch.delenv("KB_MCP_STAFF_PARTNER_TOKEN")
    assert status("/mcp", partner) == 401 and status("/mcp", tok) == 200


def test_bad_partner_key_is_ignored_and_the_chatbot_keeps_working(monkeypatch):
    tok, api = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv("KB_MCP_STAFF_TOKEN", tok)
    monkeypatch.setenv("KB_MCP_STAFF_API_TOKEN", api)
    for bad in ("short", api):
        monkeypatch.setenv("KB_MCP_STAFF_PARTNER_TOKEN", bad)
        app = service.build_server().http_app(path="/mcp")
        assert _status(app, "/mcp", bad) == 401
        app = service.build_server().http_app(path="/mcp")
        assert _status(app, "/mcp", tok) == 200
