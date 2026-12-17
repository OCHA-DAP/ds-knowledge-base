"""Tests of the staff SQL gate: what must run, and every way around it we could think of.

    python -m pytest mcp_server/staff/test_sql_gate.py -q
"""
import pytest

from mcp_server.staff.sql_gate import GateError, check_query

ALLOWED = frozenset({"public.era5", "public.polygon", "storms.nhc_storms", "storms.nhc_tracks_geo",
                     "aa.cerf_allocation", "cbpf.v_bdt_reach_by_group"})

OK = [
    "select iso3, pcode, valid_date, mean from public.era5 where iso3 = 'TCD' and adm_level = 1 "
    "and valid_date >= date '2020-01-01' order by valid_date desc limit 100",
    "select extract(year from valid_date) y, avg(mean) from public.era5 group by 1 having count(*) > 3",
    "with m as (select pcode, max(mean) mx from public.era5 group by pcode) "
    "select p.name, m.mx from m join public.polygon p using (pcode)",
    "with a as (select 1 x), b as (select x from a) select * from b",
    "with recursive r(n) as (select 1 union all select n + 1 from r where n < 5) select * from r",
    "select s.name, t.valid_time from storms.nhc_storms s join storms.nhc_tracks_geo t on true "
    "where t.valid_time > now() - interval '6 hours'",
    "select *, row_number() over (partition by iso3 order by valid_date desc) from public.era5",
    "select case when mean > 1 then 'a' else 'b' end, coalesce(mean, 0), nullif(mean, 0), "
    "greatest(mean, 1), mean is null, iso3 in ('A', 'B'), iso3 like 'T%' from public.era5",
    "select array_agg(distinct iso3 order by iso3), string_agg(pcode, ',') filter (where pcode is not null), "
    "percentile_cont(0.5) within group (order by mean) from public.era5 group by grouping sets ((iso3), ())",
    "select st_asgeojson(st_simplify(geometry, 0.01)), st_area(geometry::geography) from storms.nhc_tracks_geo",
    "select iso3 from public.era5 union all select iso3 from public.polygon",
    "select (select max(mean) from public.era5 e where e.pcode = p.pcode), "
    "exists (select 1 from public.era5) from public.polygon p",
    "select * from generate_series(date '2020-01-01', date '2020-12-01', interval '1 month') g(d)",
    "select date_trunc('month', valid_date)::date, to_char(valid_date, 'YYYY-MM'), current_date, "
    "valid_date at time zone 'UTC' from public.era5 fetch first 5 rows only",
    "select * from json_to_recordset('[{\"a\":1}]') as x(a int, b text)",
    "values (1, 'a'), (2, 'b')",
    "select * from cbpf.v_bdt_reach_by_group",
    "select substring(name from 1 for 3), position('a' in name), trim(both ' ' from name) from public.polygon",
    "select pg_catalog.lower(name), public.st_x(geometry) from storms.nhc_tracks_geo, public.polygon",
    "SELECT COUNT(*) FROM PUBLIC.ERA5",
    "select 1; ",
    "with recursive a as (select * from b), b as (select 1) select * from a",
    "with a as (select 1 x) select * from (with a as (select * from a) select * from a) s",
    "select * from only public.era5",
    "select 'a' similar to 'b', 'a' like 'b' escape '!', "
    "(date '2020-01-01', date '2020-02-01') overlaps (date '2020-01-15', date '2020-03-01')",
    "select current_date, current_timestamp, localtimestamp(2)",
    "select mean::int, mean::double precision, pcode::varchar(3), valid_date::timestamptz, "
    "array[1, 2]::bigint[], '{\"a\": 1}'::jsonb from public.era5",
    "select st_transform(geometry, 3857), row_to_json(t) from storms.nhc_tracks_geo t",
    "with r as (select iso3, rank() over (order by mean) as rank from public.era5) select rank from r",
]


def test_alias_named_like_a_function_says_what_to_do():
    with pytest.raises(GateError, match="rename that column or alias, or drop the qualifier"):
        check_query("with r as (select rank() over (order by mean) as rank from public.era5) "
                    "select r.rank from r", ALLOWED)


@pytest.mark.parametrize("sql", OK)
def test_allowed(sql):
    check_query(sql, ALLOWED)


def test_reports_relations_used():
    assert check_query("select * from public.era5 join public.polygon using (pcode)", ALLOWED) == \
        ["public.era5", "public.polygon"]


REFUSED = {
    # tables outside the catalogue, however they are reached
    "unlisted table": "select * from public.qa",
    "unlisted, quoted": 'select * from "public"."qa"',
    "unlisted via join": "select * from public.era5 join aa.assistant_question q on true",
    "unlisted in subquery": "select (select count(*) from kb_usage.events) from public.era5",
    "unlisted in CTE": "with x as (select * from aa.framework_document_page) select * from x",
    "unlisted in lateral": "select * from public.era5, lateral (select * from public.qa) q",
    "unlisted in union": "select iso3 from public.era5 union select iso3 from public.qa",
    "database-qualified": "select * from postgres.public.era5",
    "other database": "select * from listmonk.public.subscribers",
    "case trick": 'select * from public."ERA5"',
    # bare names: only CTEs in scope
    "bare table": "select * from era5",
    "bare catalog view": "select * from pg_stats",
    "bare pg_user": "select * from pg_user",
    "bare pg_ CTE name": "with pg_stats as (select 1) select * from pg_stats",
    "CTE from a sibling scope": "select * from (with qa as (select 1) select 1) s, qa",
    "CTE used before defined": "with a as (select * from b), b as (select 1) select * from a",
    "CTE seeing itself": "with a as (select * from a) select * from a",
    "subquery CTE leaking out": "select * from (with x as (select 1) select * from x) s join x on true",
    # system catalogues
    "pg_catalog qualified": "select * from pg_catalog.pg_stats",
    "pg_authid": "select rolpassword from pg_catalog.pg_authid",
    "information_schema": "select * from information_schema.columns",
    "pg_settings": "select * from pg_settings",
    # functions that run SQL or reach outside
    "query_to_xml": "select query_to_xml('select * from public.qa', true, true, '')",
    "query_to_xml qualified": "select pg_catalog.query_to_xml('select 1', true, true, '')",
    "table_to_xml": "select table_to_xml('public.qa', true, true, '')",
    "cursor_to_xml": "select cursor_to_xml('c', 1, true, true, '')",
    "ts_stat": "select * from ts_stat('select to_tsvector(command) from cron.job')",
    "dblink": "select * from dblink('dbname=listmonk', 'select 1') as t(a int)",
    "pg_read_file": "select pg_read_file('/etc/passwd')",
    "current_setting": "select current_setting('data_directory')",
    "set_config": "select set_config('statement_timeout', '0', false)",
    "pg_sleep": "select pg_sleep(100)",
    "advisory lock": "select pg_advisory_lock(1)",
    "terminate": "select pg_terminate_backend(1)",
    "to_regclass": "select to_regclass('public.qa')",
    "has_table_privilege": "select has_table_privilege('public.qa', 'select')",
    "pg_get_viewdef": "select pg_get_viewdef('aa.v_allocation')",
    "lo_import": "select lo_import('/etc/passwd')",
    "nextval": "select nextval('aa.some_seq')",
    "function in other schema": "select aa.some_function()",
    "function in FROM": "select * from pg_catalog.pg_ls_dir('.')",
    "estimated extent": "select st_estimatedextent('public', 'qa', 'geom')",
    "repeat": "select repeat('x', 1000000000)",
    "quoted function name": 'select "QUERY_TO_XML"(\'select 1\', true, true, \'\')',
    "three-part function": "select a.b.c()",
    # casts
    "regclass cast": "select 'pg_authid'::regclass",
    "regclass array cast": "select '{pg_authid}'::_regclass",
    "table row type cast": "select (null::public.qa).*",
    "bare row type cast": "select null::qa",
    "unlisted type": "select 'x'::name",
    "setof type": "select 'x'::setof text",
    "current_user": "select current_user",
    "session_user": "select session_user",
    "current_catalog": "select current_catalog",
    "current_schema": "select current_schema",
    "column-style function": "select s.pg_column_size from storms.nhc_storms s",
    "column-style on a parenthesised row": "select (s).row_to_json from storms.nhc_storms s",
    "st_transform with a PROJ string": "select st_transform(geometry, '+proj=longlat') from storms.nhc_tracks_geo",
    "format": "select format('%1000000000s', 'x')",
    "table syntax": "table public.qa",
    "CTE from one union arm in the other": "(with x as (select 1) select * from x) union all select * from x",
    "inner CTE leaking up": "with a as (select * from (with b as (select 1) select * from b) s) select * from b",
    "sibling scalar subquery": "select (with z as (select 1) select * from z), (select * from z)",
    "CTE column name is not a table": "with a(qa) as (select 1) select * from qa",
    "unlisted in limit": "select 1 from public.era5 limit (select count(*) from public.qa)",
    "unlisted in filter": "select count(*) filter (where exists (select from public.qa)) from public.era5",
    "unlisted in window": "select row_number() over (order by (select 1 from public.qa)) from public.era5",
    "unlisted in function args": "select * from generate_series(1, (select count(*) from public.qa))",
    "pg_temp": "select * from pg_temp.x",
    "update CTE": "with u as (update public.era5 set mean = 0 returning 1) select * from u",
    "regclass qualified": "select 'x'::pg_catalog.regclass",
    "regproc cast": "select 'pg_sleep'::regproc",
    "type in other schema": "select 'x'::aa.some_type",
    # statements that are not plain reads
    "two statements": "select 1; select 2",
    "insert": "insert into public.era5 values (1)",
    "update": "update public.era5 set mean = 0",
    "delete": "delete from public.era5",
    "drop": "drop table public.era5",
    "create": "create table x as select 1",
    "select into": "select * into tmp_x from public.era5",
    "for update": "select * from public.era5 for update",
    "for share": "select * from public.era5 for share",
    "data-modifying CTE": "with d as (delete from public.era5 returning *) select * from d",
    "copy": "copy public.era5 to '/tmp/x'",
    "copy program": "copy (select 1) to program 'id'",
    "explain": "explain select * from public.era5",
    "set": "set statement_timeout = 0",
    "show": "show data_directory",
    "do": "do $$ begin perform 1; end $$",
    "call": "call some_procedure()",
    "begin": "begin",
    "prepare": "prepare p as select 1",
    "execute": "execute p",
    "listen": "listen x",
    "lock": "lock table public.era5",
    "declare cursor": "declare c cursor for select 1",
    "parameter": "select * from public.era5 where iso3 = $1",
    "xmltable": "select * from xmltable('/a' passing '<a/>' columns x int path '.')",
    "tablesample": "select * from public.era5 tablesample system (10)",
    "json_table": "select * from json_table('[1]', '$[*]' columns (a int path '$'))",
    "empty": "  ",
    "syntax error": "select from where",
    "nul": "select 1\x00",
}


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_refused(name):
    with pytest.raises(GateError):
        check_query(REFUSED[name], ALLOWED)


def test_too_long():
    with pytest.raises(GateError):
        check_query("select " + " + ".join(["1"] * 10_000), ALLOWED)


@pytest.mark.parametrize("sql", [
    "select " + "1 + (" * 2000 + "1" + ")" * 2000,
    "select " + "(select " * 300 + "1" + ")" * 300,
])
def test_deep_nesting_is_refused_not_crashing(sql):
    with pytest.raises(GateError):
        check_query(sql, ALLOWED)


def test_non_public_data_is_not_in_the_catalogue():
    """Owner ruling of 2026-12-17: the assistant holds public data only, so FloodScan and the Fiji
    Met Service and Météo-France tracks, with everything built from them, are not readable."""
    from mcp_server.staff.catalog import Catalog

    cat = Catalog.load()
    out = ("public.floodscan", "app.", "storms.fms_", "storms.mfr_", "storms.swio_")
    assert [t for stage in cat.allowed for t in cat.allowed[stage] if t.startswith(out)] == []
    for table in ("public.floodscan", "app.floodscan_exposure", "storms.fms_tracks_geo",
                  "storms.mfr_tracks_geo", "storms.swio_hist_wind_exposure"):
        with pytest.raises(GateError):
            check_query(f"select * from {table}", cat.allowed_for("prod"))
