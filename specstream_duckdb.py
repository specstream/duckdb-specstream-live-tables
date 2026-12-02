"""SpecStream as live tables in DuckDB.

    con = specstream_duckdb.connect()                  DuckDB with the functions and macros below
    load_catalog(con)                                  table specstream_catalog: every family of ready lists (no key)
    load_family(con, "carriers")                       table specstream_lists: every list in one family (no key)
    load_sample(con, "/data/carriers/new", "new_carriers")   the 10 newest rows of a list (no key)

In SQL, with SPECSTREAM_API_KEY set:

    SELECT * FROM web_search('duckdb iceberg support', 5);            one row per live source
    SELECT specstream_answer('Who maintains DuckDB?');                JSON: value, page, sources
    SELECT * FROM read_page('https://duckdb.org/why_duckdb');         one row: url, status, title, text

web_search is the fast tier ($1 per 1,000 searches), specstream_answer the default tier ($5 per 1,000),
read_page the Extract API ($0.80 per 1,000 pages read). A NULL argument returns NULL and makes no call,
and the same call twice in a session is sent once.
"""

from __future__ import annotations

import functools
import json
import os
import tempfile
import urllib.parse
import urllib.request

import duckdb

import specstream_client as ss

SITE = os.environ.get("SPECSTREAM_SITE", "https://specstream.ai").rstrip("/")
SOURCE_STRUCT = '[{"rank": "INTEGER", "url": "VARCHAR", "title": "VARCHAR", "site": "VARCHAR", "snippet": "VARCHAR", "published": "VARCHAR"}]'
PAGE_STRUCT = '{"url": "VARCHAR", "status": "VARCHAR", "title": "VARCHAR", "published": "VARCHAR", "text": "VARCHAR"}'


@functools.lru_cache(maxsize=2048)
def _search(q: str, num: int) -> str:
    return json.dumps(ss.sources(ss.web_search(q[:2000], speed="fast", num=num)))


@functools.lru_cache(maxsize=2048)
def _answer(q: str) -> str:
    data = ss.web_search(q[:2000], speed="default")
    value, page = ss.answer(data)
    return json.dumps({"value": value, "page": page, "sources": [s["url"] for s in ss.sources(data)]})


@functools.lru_cache(maxsize=512)
def _read(url: str) -> str:
    found = ss.pages(ss.extract([url]))
    page = found[0] if found else {"url": url, "status": "error", "title": "", "published": None, "text": ""}
    return json.dumps({**page, "title": page["title"] or None, "text": page["text"] or None})


def register(con: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """Adds the SpecStream functions and table macros to a DuckDB connection."""
    con.create_function("specstream_search", lambda q, num: _search(q, int(num or 10)), ["VARCHAR", "INTEGER"], "VARCHAR")
    con.create_function("specstream_answer", _answer, ["VARCHAR"], "VARCHAR")
    con.create_function("specstream_read", _read, ["VARCHAR"], "VARCHAR")
    con.execute(f"""
        CREATE OR REPLACE MACRO web_search(q, num := 10) AS TABLE
        SELECT unnest(from_json(specstream_search(q, num), '{SOURCE_STRUCT}'), recursive := true);
        CREATE OR REPLACE MACRO read_page(url) AS TABLE
        SELECT unnest(from_json(specstream_read(url), '{PAGE_STRUCT}'));
    """)
    return con


def connect(database: str = ":memory:") -> duckdb.DuckDBPyConnection:
    return register(duckdb.connect(database))


def _fetch(url: str, suffix: str) -> str:
    """Downloads a public file to a temporary path DuckDB can read (no httpfs extension needed)."""
    request = urllib.request.Request(url, headers={"User-Agent": ss.USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=90) as reply:
        body = reply.read()
    handle, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(handle, "wb") as out:
        out.write(body)
    return path


def load_catalog(con, url: str | None = None) -> int:
    """Table specstream_catalog: family, name, path, lists, rows, min_price_usd, max_price_usd. Free, no key."""
    path = _fetch(url or f"{SITE}/data/lists.json", ".json")
    try:
        con.execute(f"CREATE OR REPLACE TABLE specstream_catalog AS SELECT unnest(families, recursive := true) FROM read_json('{path}')")
    finally:
        os.unlink(path)
    return con.execute("SELECT count(*) FROM specstream_catalog").fetchone()[0]


def load_family(con, family: str, url: str | None = None) -> int:
    """Table specstream_lists: every list one family sells, with title, page, rows, price_usd, period. Free."""
    path = _fetch(url or f"{SITE}/data/lists/{urllib.parse.quote(family)}.json", ".json")
    try:
        con.execute(f"""CREATE OR REPLACE TABLE specstream_lists AS
            SELECT l.title, l.page, l.rows, l.price_usd, l.period, l.updated
            FROM (SELECT unnest(lists) AS l FROM read_json('{path}', maximum_object_size = 268435456))""")
    finally:
        os.unlink(path)
    return con.execute("SELECT count(*) FROM specstream_lists").fetchone()[0]


def load_sample(con, page: str, table: str, url: str | None = None) -> int:
    """The 10 newest rows of one list, with its own columns, as a table. Free, no key.
    Contact columns such as Phone and Email are blank in a sample."""
    if not table.isidentifier():
        raise ValueError("table must be a plain SQL name")
    base = os.environ.get("SPECSTREAM_API_BASE", "https://api.specstream.ai").rstrip("/")
    query = urllib.parse.urlencode({"page": page, "format": "csv"})
    path = _fetch(url or f"{base}/v1/data/lists/sample?{query}", ".csv")
    try:
        con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_csv('{path}', header = true, all_varchar = true)")
    finally:
        os.unlink(path)
    return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
