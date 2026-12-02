"""Live check with no key: the public catalog and a free sample as DuckDB tables, and a made up key refused.
Spends nothing: the catalog and samples are free, and a refused key runs no search.

    python check_live.py
"""

import os

import specstream_duckdb as sd

con = sd.connect()
families = sd.load_catalog(con)
lists, rows = con.execute("SELECT sum(lists), sum(rows) FROM specstream_catalog").fetchone()
print(f"specstream_catalog: {families} families, {lists:,} lists, {rows:,} rows")
for family, name, n in con.execute("SELECT family, name, rows FROM specstream_catalog ORDER BY rows DESC LIMIT 3").fetchall():
    print(f"  {family:20} {n:>12,}  {name}")
print(f"specstream_lists (carriers): {sd.load_family(con, 'carriers'):,} lists")
print(f"new_carriers sample: {sd.load_sample(con, '/data/carriers/new', 'new_carriers')} rows")
print(con.execute('SELECT "Legal name", "State", "Added by FMCSA" FROM new_carriers LIMIT 3').fetchall())

os.environ["SPECSTREAM_API_KEY"] = "made-up-key"
try:
    con.execute("SELECT * FROM web_search('duckdb live tables')").fetchall()
    raise SystemExit("expected a 401 for a made up key")
except Exception as error:  # DuckDB wraps the Python error
    assert "401" in str(error), error
    print("web_search with a made up key: 401 invalid_token, no search run. Set SPECSTREAM_API_KEY to search.")
