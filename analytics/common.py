"""Shared helpers: database location and a tiny SQL-file runner."""
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "analytics.duckdb"


def connect(path=DB_PATH, read_only=False):
    return duckdb.connect(str(path), read_only=read_only)


def run_sql_file(con, name):
    """Run every statement of analytics/sql/<name> (statements are separated by ';')."""
    for statement in (HERE / "sql" / name).read_text(encoding="utf-8").split(";"):
        if statement.strip():
            con.execute(statement)
