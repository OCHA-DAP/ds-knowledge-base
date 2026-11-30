"""The SQL gate of the staff data endpoint: a query runs only if it reads catalogued relations.

The endpoint connects with the team's ordinary read logins, which can read far more than the
catalogue lists (on dev the read login is in `pg_read_all_data`). So this gate, not the login, is
the boundary, and it is built to refuse anything it does not positively recognise:

* the text is parsed by Postgres's own parser (pglast = libpg_query), never by regex;
* exactly one statement, and it must be a plain SELECT (set operations and VALUES included);
* every node in the parse tree must be of a type on ``_NODES``. Anything else — data-modifying
  CTEs, SELECT INTO, FOR UPDATE, parameters, XMLTABLE, JSON_TABLE, TABLESAMPLE, the SQL/JSON
  constructors — is refused;
* every table or view must be named with its schema and be in the catalogue for that stage. A bare
  name is accepted only where it is a CTE in scope (Postgres resolves CTE names before tables);
  `pg_catalog` and `information_schema` are never in the catalogue, and a bare name starting
  with ``pg_`` is refused outright, because `pg_catalog` is searched before any search path;
* every function must be on ``FUNCTIONS``, unqualified or qualified with `pg_catalog` / `public`.
  This is what stops functions that run SQL handed to them as a string (`query_to_xml`,
  `table_to_xml`, `cursor_to_xml`, `ts_stat`, `dblink`…), read files or settings, or take locks;
* casts to the reg* types (which look names up in the system catalogues) are refused.

The executor adds the second layer: a READ ONLY transaction, a statement timeout, a row cap, and a
connection that is never shared with anything else (see service.py).
"""
from __future__ import annotations

from pglast import ast, parse_sql
from pglast.parser import ParseError

MAX_SQL_CHARS = 20_000
_MAX_DEPTH = 300


class GateError(ValueError):
    """The query was refused; the message says why, in words the model can act on."""


# Parse-tree node types a read query is allowed to contain. Anything not listed is refused.
_NODES = frozenset({
    "SelectStmt", "WithClause", "CommonTableExpr", "ResTarget", "ColumnRef", "A_Star", "A_Const",
    "String", "Integer", "Float", "Boolean", "BitString", "A_Expr", "BoolExpr", "NullTest",
    "BooleanTest", "CaseExpr", "CaseWhen", "CoalesceExpr", "MinMaxExpr", "SubLink", "RowExpr",
    "A_ArrayExpr", "A_Indirection", "A_Indices", "TypeCast", "TypeName", "CollateClause",
    "FuncCall", "NamedArgExpr", "WindowDef", "SortBy", "GroupingSet", "GroupingFunc",
    "RangeVar", "RangeSubselect", "RangeFunction", "JoinExpr", "Alias", "ColumnDef",
    "SQLValueFunction",
})

# Functions a query may call. Plain analysis only: aggregates, window functions, arithmetic,
# text, dates, JSON, arrays, a read-only slice of PostGIS. Nothing that runs SQL from a string,
# reads files, settings or the system catalogues, sleeps, locks, or writes; no repeat/lpad/rpad,
# which make the server allocate a value of any size in one call.
FUNCTIONS = frozenset("""
count sum avg min max stddev stddev_pop stddev_samp variance var_pop var_samp corr covar_pop
covar_samp regr_slope regr_intercept regr_r2 regr_count regr_avgx regr_avgy percentile_cont
percentile_disc mode array_agg string_agg json_agg jsonb_agg json_object_agg jsonb_object_agg
bool_and bool_or every bit_and bit_or
row_number rank dense_rank percent_rank cume_dist ntile lag lead first_value last_value nth_value
abs ceil ceiling floor round trunc sqrt cbrt exp ln log log10 power pow mod sign div pi degrees
radians sin cos tan asin acos atan atan2 width_bucket random greatest least
lower upper initcap length char_length octet_length substr substring left right trim btrim ltrim
rtrim replace translate split_part strpos position overlay concat concat_ws reverse
format starts_with regexp_replace regexp_match regexp_matches regexp_split_to_array
regexp_split_to_table regexp_like regexp_count regexp_substr string_to_array array_to_string
to_char to_number to_date to_timestamp md5 quote_literal quote_ident chr ascii unaccent
to_tsvector to_tsquery plainto_tsquery websearch_to_tsquery ts_rank ts_headline
now clock_timestamp statement_timestamp transaction_timestamp timeofday date_trunc date_part
extract age make_date make_time make_timestamp make_timestamptz make_interval justify_days
justify_hours justify_interval date_bin isfinite timezone
to_json to_jsonb row_to_json array_to_json json_build_object jsonb_build_object json_build_array
jsonb_build_array json_object jsonb_object json_array_length jsonb_array_length
json_array_elements jsonb_array_elements json_array_elements_text jsonb_array_elements_text
json_each jsonb_each json_each_text jsonb_each_text json_extract_path jsonb_extract_path
json_extract_path_text jsonb_extract_path_text json_object_keys jsonb_object_keys json_typeof
jsonb_typeof jsonb_strip_nulls jsonb_pretty json_to_record jsonb_to_record json_to_recordset
jsonb_to_recordset json_populate_record jsonb_populate_record jsonb_path_query
jsonb_path_query_array jsonb_path_query_first jsonb_path_exists jsonb_set jsonb_insert
array_length array_lower array_upper array_position array_positions array_remove array_replace
array_append array_prepend array_cat cardinality unnest generate_series generate_subscripts
coalesce nullif num_nonnulls num_nulls pg_typeof
st_x st_y st_z st_m st_srid st_area st_length st_perimeter st_distance st_distancesphere
st_distancespheroid st_dwithin st_intersects st_contains st_within st_covers st_coveredby
st_touches st_overlaps st_crosses st_disjoint st_equals st_intersection st_union st_difference
st_buffer st_centroid st_pointonsurface st_envelope st_extent st_makeenvelope st_makepoint
st_point st_setsrid st_transform st_astext st_asewkt st_asgeojson st_geomfromtext
st_geomfromgeojson st_geomfromewkt st_geometrytype st_isvalid st_makevalid st_isempty st_simplify
st_simplifypreservetopology st_npoints st_numpoints st_numgeometries st_geometryn st_xmin st_xmax
st_ymin st_ymax st_collect st_convexhull st_boundary st_startpoint st_endpoint st_makeline
st_azimuth st_dump st_subdivide st_force2d st_reduceprecision st_snaptogrid st_closestpoint
st_shortestline st_maxdistance st_lineinterpolatepoint st_linelocatepoint st_segmentize
st_exteriorring st_multi st_collectionextract st_hausdorffdistance st_frechetdistance
geography geometry
""".split())

_FUNC_SCHEMAS = (None, "pg_catalog", "public")
# Casting to these looks names up in the system catalogues (regclass: 'pg_authid'::regclass …).
_BLOCKED_TYPES = frozenset("""
regclass regproc regprocedure regoper regoperator regtype regrole regnamespace regconfig
regdictionary regcollation
""".split())


def _names(nodes) -> list[str]:
    return [n.sval for n in (nodes or ()) if isinstance(n, ast.String)]


class _Walker:
    def __init__(self, allowed: frozenset[str]):
        self.allowed = allowed
        self.used: set[str] = set()

    def walk(self, node, scope: frozenset[str], depth: int = 0) -> None:
        if depth > _MAX_DEPTH:
            raise GateError("the query is nested too deeply")
        if node is None or isinstance(node, (str, int, float, bool)):
            return
        if isinstance(node, (list, tuple)):
            for n in node:
                self.walk(n, scope, depth + 1)
            return
        if not isinstance(node, ast.Node):
            return  # enum values and other scalars
        kind = type(node).__name__
        if kind not in _NODES:
            raise GateError(f"{kind} is not allowed: only plain SELECT queries over the catalogue run here")
        handler = getattr(self, f"_{kind}", None)
        if handler is not None:
            handler(node, scope, depth)
            return
        self._children(node, scope, depth)

    def _children(self, node, scope, depth, skip=()):
        for attr in node.__slots__:
            if attr in skip:
                continue
            self.walk(getattr(node, attr), scope, depth + 1)

    # --- statements and scope ---------------------------------------------------------------
    def _SelectStmt(self, node, scope, depth):
        if node.intoClause is not None:
            raise GateError("SELECT … INTO is not allowed")
        if node.lockingClause:
            raise GateError("FOR UPDATE / FOR SHARE is not allowed")
        inner = scope
        if node.withClause is not None:
            inner = self._with(node.withClause, scope, depth)
        self._children(node, inner, depth, skip=("withClause",))

    def _with(self, wc, scope, depth) -> frozenset[str]:
        ctes = list(wc.ctes or ())
        names = []
        for c in ctes:
            if not isinstance(c, ast.CommonTableExpr):
                raise GateError("unexpected WITH entry")
            if c.ctename.startswith("pg_"):
                raise GateError("a CTE name may not start with pg_")
            names.append(c.ctename)
        if wc.recursive:
            # WITH RECURSIVE: every CTE sees every name of the clause, itself included
            inner = scope | frozenset(names)
            for c in ctes:
                self._cte(c, inner, depth)
            return inner
        cur = scope
        for c in ctes:   # plain WITH: a CTE sees the ones before it, not itself
            self._cte(c, cur, depth)
            cur = cur | {c.ctename}
        return cur

    def _cte(self, c, scope, depth):
        for attr in c.__slots__:
            if attr == "ctename":
                continue
            self.walk(getattr(c, attr), scope, depth + 1)

    def _CommonTableExpr(self, node, scope, depth):
        raise GateError("unexpected CTE outside a WITH clause")

    # --- relations ----------------------------------------------------------------------------
    def _RangeVar(self, node, scope, depth):
        if node.catalogname:
            raise GateError("name tables as schema.table, without a database name")
        rel = node.relname
        if node.schemaname is None:
            if rel in scope and not rel.startswith("pg_"):
                return  # a CTE in scope
            raise GateError(f"name '{rel}' with its schema (e.g. storms.nhc_storms); see data_catalog")
        key = f"{node.schemaname}.{rel}"
        if key not in self.allowed:
            raise GateError(f"{key} is not in the data catalogue for this stage; see data_catalog")
        self.used.add(key)

    # --- functions and types --------------------------------------------------------------------
    def _FuncCall(self, node, scope, depth):
        names = _names(node.funcname)
        if not names or len(names) > 2 or len(names) != len(node.funcname or ()):
            raise GateError("unexpected function name")
        name = names[-1]
        schema = names[0] if len(names) == 2 else None
        if schema not in _FUNC_SCHEMAS or name not in FUNCTIONS:
            raise GateError(f"function {'.'.join(names)}() is not allowed here")
        self._children(node, scope, depth, skip=("funcname",))

    def _TypeName(self, node, scope, depth):
        names = _names(node.names)
        if len(names) != len(node.names or ()) or not names or len(names) > 2:
            raise GateError("unexpected type name")
        if len(names) == 2 and names[0] not in ("pg_catalog", "public"):
            raise GateError(f"type {'.'.join(names)} is not allowed here")
        if names[-1] in _BLOCKED_TYPES:
            raise GateError(f"casting to {names[-1]} is not allowed")
        self._children(node, scope, depth, skip=("names",))


def check_query(sql: str, allowed: frozenset[str]) -> list[str]:
    """Return the catalogued relations `sql` reads, or raise GateError saying why it can't run."""
    if not isinstance(sql, str) or not sql.strip():
        raise GateError("empty query")
    if len(sql) > MAX_SQL_CHARS:
        raise GateError(f"query longer than {MAX_SQL_CHARS} characters")
    if "\x00" in sql:
        raise GateError("query contains a NUL character")
    try:
        stmts = parse_sql(sql)
    except ParseError as e:
        raise GateError(f"syntax error: {e}") from None
    if len(stmts) != 1:
        raise GateError("send exactly one statement")
    stmt = stmts[0].stmt
    if not isinstance(stmt, ast.SelectStmt):
        raise GateError(f"only SELECT queries run here, not {type(stmt).__name__}")
    w = _Walker(frozenset(allowed))
    w.walk(stmt, frozenset())
    return sorted(w.used)
