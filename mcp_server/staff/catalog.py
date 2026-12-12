"""The staff data catalogue (catalog.yml): what the staff data endpoint may read, and what it says
about each table.

    python -m mcp_server.staff.catalog --check     # every live table: included / excluded / NEW

Columns, keys and row counts come from the KB's daily DB snapshots
(infrastructure/.db-catalog{,-dev}.json), so describing a table never queries the system catalogues.
"""
from __future__ import annotations

import fnmatch
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CATALOG_FILE = HERE / "catalog.yml"
STAGES = ("prod", "dev")
_NAME = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")
_SNAPSHOT = {"prod": "infrastructure/.db-catalog.json", "dev": "infrastructure/.db-catalog-dev.json"}


@dataclass
class Group:
    id: str
    stage: str
    label: str
    about: str
    page: str | None
    licence: str | None
    tables: list[str] = field(default_factory=list)


class Catalog:
    def __init__(self, groups: list[Group], excluded: list[dict]):
        self.groups = groups
        self.excluded = excluded
        self.allowed = {s: frozenset(t for g in groups if g.stage == s for t in g.tables) for s in STAGES}
        self.group_of = {(g.stage, t): g for g in groups for t in g.tables}

    @classmethod
    def load(cls, path: Path = CATALOG_FILE) -> "Catalog":
        doc = yaml.safe_load(path.read_text())
        if doc.get("version") != 1:
            raise ValueError("catalog.yml: unknown version")
        groups, seen = [], set()
        for g in doc.get("groups") or []:
            gid, stage = g.get("id"), g.get("stage")
            if stage not in STAGES:
                raise ValueError(f"catalog.yml group {gid}: stage must be prod or dev")
            tables = g.get("tables") or []
            for t in tables:
                if not isinstance(t, str) or not _NAME.match(t):
                    # no globs, no quoting, no odd characters: one plain schema.table per entry
                    raise ValueError(f"catalog.yml group {gid}: {t!r} is not a plain schema.table name")
                if t.split(".")[0] in ("pg_catalog", "information_schema", "pg_toast"):
                    raise ValueError(f"catalog.yml group {gid}: system schemas are never readable")
                if (stage, t) in seen:
                    raise ValueError(f"catalog.yml: {stage} {t} is listed twice")
                seen.add((stage, t))
            groups.append(Group(gid, stage, g.get("label", gid), " ".join(str(g.get("about", "")).split()),
                                g.get("page"), g.get("licence"), list(tables)))
        return cls(groups, list(doc.get("excluded") or []))

    def allowed_for(self, stage: str) -> frozenset[str]:
        if stage not in STAGES:
            raise ValueError("stage must be 'prod' or 'dev'")
        return self.allowed[stage]

    def exclusion_reason(self, stage: str, table: str) -> str | None:
        for ex in self.excluded:
            if ex.get("stage") in ("*", stage) and any(fnmatch.fnmatchcase(table, p) for p in ex.get("tables") or []):
                return ex.get("reason")
        return None


def load_snapshot(kb_root: Path, stage: str) -> dict:
    p = kb_root / _SNAPSHOT[stage]
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {"relations": {}, "introspected": None}


def coverage(cat: Catalog, kb_root: Path) -> dict[str, dict[str, list[str]]]:
    """Per stage: included, excluded on purpose, NEW (in the DB, in neither list), and listed but gone."""
    out = {}
    for stage in STAGES:
        live = set(load_snapshot(kb_root, stage).get("relations", {}))
        allowed = cat.allowed[stage]
        out[stage] = {
            "included": sorted(live & allowed),
            "excluded": sorted(t for t in live - allowed if cat.exclusion_reason(stage, t)),
            "new": sorted(t for t in live - allowed if not cat.exclusion_reason(stage, t)),
            "missing": sorted(allowed - live),
        }
    return out


def main(argv: list[str]) -> int:
    kb_root = HERE.parent.parent
    cat = Catalog.load()
    rep = coverage(cat, kb_root)
    bad = 0
    for stage, r in rep.items():
        print(f"{stage}: {len(r['included'])} readable, {len(r['excluded'])} excluded on purpose, "
              f"{len(r['new'])} new (unreviewed, not readable), {len(r['missing'])} listed but not in the DB")
        for t in r["new"]:
            print(f"  NEW      {t}")
        for t in r["missing"]:
            print(f"  MISSING  {t}")
            bad += 1
    return 1 if ("--check" in argv and bad) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
