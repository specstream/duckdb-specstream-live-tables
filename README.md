# SpecStream live tables for DuckDB

Query the live web and SpecStream's catalog of ready data lists in DuckDB SQL. One file, [`specstream_duckdb.py`](specstream_duckdb.py), adds table macros and functions to any DuckDB connection:

```python
import specstream_duckdb as sd

con = sd.connect()
con.sql("SELECT rank, title, url, published FROM web_search('duckdb iceberg write support', 5)").show()
con.sql("SELECT specstream_answer('Which company maintains DuckDB?')::JSON->>'value'").show()
con.sql("SELECT title, left(text, 400) FROM read_page('https://duckdb.org/why_duckdb')").show()
```

| In SQL | What it is | Price |
|---|---|---|
| `web_search(q, num := 10)` | a table: `rank`, `url`, `title`, `site`, `snippet`, `published` of each live source | $1 per 1,000 searches (fast tier) |
| `specstream_answer(q)` | JSON: the `value`, the `page` it was read from, and `sources` | $5 per 1,000 searches (default tier) |
| `read_page(url)` | a table of one row: `url`, `status`, `title`, `published`, `text` as Markdown | $0.80 per 1,000 pages read |
| `specstream_search(q, num)`, `specstream_read(url)` | the same as JSON text, for use per row | as above |

A NULL argument returns NULL and makes no call, and a call repeated in a session is sent once, so enriching a column with many repeated values pays for each value once:

```sql
SELECT name, specstream_answer('Where is ' || name || ' headquartered?')::JSON->>'value' AS hq
FROM vendors;
```

## The catalog of ready lists, no key

SpecStream sells 326,361 ready data lists with 194.4M rows across 73 families (read December 2, 2026). The catalog and a sample of the 10 newest rows of any list are free and need no key:

```python
sd.load_catalog(con)                                   # table specstream_catalog
sd.load_family(con, "carriers")                        # table specstream_lists
sd.load_sample(con, "/data/carriers/new", "new_carriers")
con.sql("SELECT family, name, lists, rows FROM specstream_catalog ORDER BY rows DESC LIMIT 5").show()
```

The files are downloaded with the standard library, so DuckDB needs no `httpfs` extension. In a sample, contact columns such as Phone and Email are blank; the full rows come with a key through the [data catalog](https://specstream.ai/data). For Polars DataFrames and Parquet exports of the same lists, see [duckdb-polars-specstream-datasets](https://github.com/specstream/duckdb-polars-specstream-datasets).

## Check it live without a key

```bash
pip install -r requirements.txt
python check_live.py
```

```
specstream_catalog: 73 families, 326,361 lists, 194,379,203 rows
  businesses             39,578,217  Businesses by kind and place
  uk-companies           27,204,585  UK companies
  awards                 16,997,664  Federal contract awards
specstream_lists (carriers): 5,434 lists
new_carriers sample: 10 rows
web_search with a made up key: 401 invalid_token, no search run. Set SPECSTREAM_API_KEY to search.
```

The catalog and the sample are free, and a made up key is refused before any search runs, so the check spends nothing.

## Test

```bash
python -m unittest discover -s tests -v
```

The tests run every macro and function against a local stand-in for the API ([`tests/mock_specstream.py`](tests/mock_specstream.py)) and local copies of the catalog files: sources with null title, site, snippet and date, a search with no sources, an answer with no value, a NULL argument, a repeated value sent once, a blocked page with no text, a 503 sent again, a made up key refused with 401, a catalog family with null prices, a list with a null period, and a sample with blank Phone and Email. They need no key and spend nothing. Tested on DuckDB 2.0.1 and Python 3.12.

## Prices

| | Price |
|---|---|
| Fast search (`speed: "fast"`), up to 10 results | $1 per 1,000 searches, 937 ms median over 6,548 live calls in the 7 days to December 1, 2026 |
| Default search, with a cited answer when the question has one | $5 per 1,000 searches |
| Extract, a page read as Markdown | $0.80 per 1,000 pages read |
| Free credit on sign up | $2, which is 2,000 fast searches or 2,500 pages read, no card |
| [Monthly Pro Pass](https://specstream.ai/v1/billing/credit-plans/checkout?plan=starter) | $49 a month: 5,000 ready list rows a month and $49 of API credit |

SpecStream is the live web data engine: first on WideSearch and 99 on SimpleQA Verified ([benchmarks](https://specstream.ai/benchmarks)).

## Links

* Data catalog: [specstream.ai/data](https://specstream.ai/data)
* Search API: [specstream.ai/search-api](https://specstream.ai/search-api)
* Extract API: [specstream.ai/extract-api](https://specstream.ai/extract-api)
* API reference: [specstream.ai/docs/api](https://specstream.ai/docs/api)
* Prices: [specstream.ai/pricing](https://specstream.ai/pricing)
* Get a key: [specstream.ai/workspace](https://specstream.ai/workspace)

## Related data and plans

* Open samples with DOIs: [UK new companies 2026](https://zenodo.org/records/24810777), [industrial manufacturers in 45 countries](https://zenodo.org/records/24808956) and [chain store locations across 11 countries](https://zenodo.org/records/24814024)
* API reference, quickstarts and the MCP server: [specstream.ai/docs](https://specstream.ai/docs)
* Every request ready to run in Postman: [SpecStream API collection](https://www.postman.com/specstream-9463290/specstream/collection/b1o0cmn/specstream-api)
* Ready datasets searched in plain words: [dataset finder](https://specstream.ai/tools/dataset-finder)
* Current offers: [specstream.ai/deals](https://specstream.ai/deals)
* Monthly plans: Starter $49, Growth $199 and Scale $499, each fee paid back as API credit; Enterprise from $2,500 a month. Every new account starts with $2 of credit, no card: [specstream.ai/pricing](https://specstream.ai/pricing)

## License

MIT
