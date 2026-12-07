"""Shared helpers: database location, connection and a SQL-file runner."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "analytics.duckdb"


def connect(path=DB_PATH, read_only=False):
    import duckdb   # imported here so the pure-Python parts (validation, forecast helpers) work without it
    return duckdb.connect(str(path), read_only=read_only)


def split_sql(text):
    """Split a SQL script into statements on ';' - but not inside quotes and not inside -- comments."""
    statements, buf, quote = [], [], None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                if text[i + 1:i + 2] == quote:       # doubled quote = escaped quote
                    buf.append(quote)
                    i += 1
                else:
                    quote = None
        elif ch in "'\"":
            quote = ch
            buf.append(ch)
        elif text.startswith("--", i):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        elif ch == ";":
            statements.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    statements.append("".join(buf).strip())
    return [s for s in statements if s]


def run_sql_file(con, name):
    for statement in split_sql((HERE / "sql" / name).read_text(encoding="utf-8")):
        con.execute(statement)
