import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from mock_specstream import Mock  # noqa: E402

import specstream_duckdb as sd  # noqa: E402

FIX = HERE / "fixtures"


class LiveTablesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = Mock().__enter__()
        os.environ["SPECSTREAM_API_BASE"] = cls.mock.base
        os.environ["SPECSTREAM_API_KEY"] = "test-key"

    @classmethod
    def tearDownClass(cls):
        cls.mock.__exit__(None, None, None)

    def setUp(self):
        for f in (sd._search, sd._answer, sd._read):
            f.cache_clear()
        self.mock.calls.clear()
        self.con = sd.connect()

    def test_web_search_table(self):
        rows = self.con.execute("SELECT rank, url, published FROM web_search('duckdb iceberg', 3) ORDER BY rank").fetchall()
        self.assertEqual(rows, [(1, "https://example.com/1", "2026-11-30"), (2, "https://example.com/2", None), (3, "https://example.com/3", None)])
        self.assertEqual(self.mock.calls[0]["body"], {"q": "duckdb iceberg", "speed": "fast", "num": 3})

    def test_web_search_nulls_and_empty(self):
        self.assertEqual(self.con.execute("SELECT url, title, site, snippet, published FROM web_search('nulls please')").fetchall(),
                         [("https://example.org/a", "", "", "", None)])
        self.assertEqual(self.con.execute("SELECT count(*) FROM web_search('nothing at all')").fetchone()[0], 0)

    def test_answer_and_null_argument(self):
        got = json.loads(self.con.execute("SELECT specstream_answer('answer: units')").fetchone()[0])
        self.assertEqual(got["value"], "42 units")
        self.assertIsNone(self.con.execute("SELECT specstream_answer(NULL)").fetchone()[0])
        none = json.loads(self.con.execute("SELECT specstream_answer('nothing known')").fetchone()[0])
        self.assertIsNone(none["value"])
        self.assertEqual(none["sources"], [])

    def test_per_row_enrichment_sends_each_value_once(self):
        self.con.execute("CREATE TABLE vendors AS SELECT * FROM (VALUES ('Fivetran'), ('Airbyte'), ('Fivetran'), (NULL)) t(name)")
        rows = self.con.execute("SELECT name, specstream_answer('answer: ' || name)::JSON->>'value' FROM vendors").fetchall()
        self.assertEqual(sorted(r[1] or "" for r in rows), ["", "42 units", "42 units", "42 units"])
        self.assertEqual(len(self.mock.calls), 2)

    def test_read_page(self):
        row = self.con.execute("SELECT url, status, title, text FROM read_page('https://example.com/a')").fetchone()
        self.assertEqual(row[1], "ok")
        self.assertIn("Main text", row[3])
        blocked = self.con.execute("SELECT status, title, text FROM read_page('https://blocked.example/x')").fetchone()
        self.assertEqual(blocked, ("blocked", None, None))

    def test_busy_then_ok(self):
        self.assertEqual(self.con.execute("SELECT count(*) FROM web_search('busy hour', 2)").fetchone()[0], 2)

    def test_bad_key(self):
        os.environ["SPECSTREAM_API_KEY"] = "bad-key"
        try:
            with self.assertRaises(Exception) as caught:
                self.con.execute("SELECT * FROM web_search('a refused key')").fetchall()
        finally:
            os.environ["SPECSTREAM_API_KEY"] = "test-key"
        self.assertIn("401", str(caught.exception))

    def test_catalog_family_and_sample_from_files(self):
        self.assertEqual(sd.load_catalog(self.con, (FIX / "lists.json").as_uri()), 3)
        top = self.con.execute("SELECT family, rows FROM specstream_catalog ORDER BY rows DESC LIMIT 1").fetchone()
        self.assertEqual(top, ("carriers", 5342229))
        self.assertIsNone(self.con.execute("SELECT min_price_usd FROM specstream_catalog WHERE family = 'agencies'").fetchone()[0])
        self.assertEqual(sd.load_family(self.con, "carriers", (FIX / "carriers.json").as_uri()), 2)
        self.assertEqual(self.con.execute("SELECT count(*) FROM specstream_lists WHERE period IS NULL").fetchone()[0], 1)
        self.assertEqual(sd.load_sample(self.con, "/data/carriers/new", "new_carriers", (FIX / "sample.csv").as_uri()), 2)
        phone, email = self.con.execute('SELECT "Phone", "Email" FROM new_carriers LIMIT 1').fetchone()
        self.assertIn(phone, (None, ""))
        with self.assertRaises(ValueError):
            sd.load_sample(self.con, "/data/x", "bad name; drop", (FIX / "sample.csv").as_uri())


if __name__ == "__main__":
    unittest.main()
