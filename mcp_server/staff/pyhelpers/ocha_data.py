"""Read the OCHA Centre for Humanitarian Data's endorsed tables from Python.

    from ocha_data import query, catalog
    df = query("select iso3, valid_date, mean from public.era5 where iso3 = 'TCD'", stage="prod")

One SELECT per call; every table named as schema.table and in the data catalogue (catalog() lists
the groups and their tables, with the stage each lives on). Returns a pandas DataFrame.
"""
import io
import json
import os
import urllib.error
import urllib.request
import warnings

_URL = os.environ.get("OCHA_DATA_URL", "").rstrip("/")
_TOKEN = os.environ.get("OCHA_DATA_TOKEN", "")


def _request(path, body=None):
    req = urllib.request.Request(
        _URL + path, method="POST" if body is not None else "GET",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {_TOKEN}", "Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=90)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", "")
        except Exception:  # noqa: BLE001
            msg = ""
        raise RuntimeError(msg or f"data service answered HTTP {e.code}") from None


def query(sql, stage="prod", max_rows=50_000):
    """Run one read-only SELECT on `stage` ('prod' or 'dev') and return a DataFrame."""
    import pandas as pd

    resp = _request("/query", {"sql": sql, "stage": stage, "max_rows": int(max_rows), "format": "parquet"})
    df = pd.read_parquet(io.BytesIO(resp.read()))
    stopped = resp.headers.get("X-Capped", "0")
    if stopped == "rows":
        warnings.warn(f"only the first {len(df):,} rows came back; raise max_rows (up to 250,000) "
                      "or aggregate in SQL", stacklevel=2)
    elif stopped == "size":
        warnings.warn(f"only the first {len(df):,} rows came back: the result passed 100 MB; select fewer "
                      "columns, aggregate, or simplify geometry in SQL", stacklevel=2)
    return df


def catalog():
    """The data catalogue: a list of groups, each with its stage, description and tables."""
    return json.loads(_request("/catalog").read())["groups"]
