import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import HERE, split_sql  # noqa: E402


def test_split_sql_ignores_semicolons_in_comments_and_strings():
    sql = "-- a; comment\nSELECT 'a;b' AS x;  SELECT \"c;d\";\n-- trailing; comment\nSELECT 1"
    assert split_sql(sql) == ["SELECT 'a;b' AS x", 'SELECT "c;d"', "SELECT 1"]


def test_split_sql_handles_escaped_quotes_and_blank_input():
    assert split_sql("SELECT 'it''s; fine'; SELECT 2;") == ["SELECT 'it''s; fine'", "SELECT 2"]
    assert split_sql("  ;; \n") == []


def test_shipped_sql_files_split_into_the_expected_statements():
    schema = split_sql((HERE / "sql" / "schema.sql").read_text(encoding="utf-8"))
    views = split_sql((HERE / "sql" / "views.sql").read_text(encoding="utf-8"))
    assert len(schema) == 6 and all(s.startswith("CREATE TABLE IF NOT EXISTS") for s in schema)
    assert len(views) == 4 and all(s.startswith("CREATE OR REPLACE VIEW") for s in views)
