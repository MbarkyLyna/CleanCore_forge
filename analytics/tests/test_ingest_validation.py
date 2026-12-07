"""Validation rules of ingest.py. Pure pandas: no DuckDB needed."""
import datetime
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ingest  # noqa: E402

TODAY = datetime.date(2025, 6, 15)
HEADER = "invoice_id,invoice_date,supplier_id,supplier_name,cost_center_id,cost_center_name,amount,currency"


def frame(*rows, header=HEADER):
    return pd.read_csv(io.StringIO("\n".join([header, *rows]) + "\n"), dtype=str, keep_default_na=False)


def good(i="A1", date="2025-01-31", sup="0042", amount="100.50", cur="EUR"):
    return f'{i},{date},{sup},Acme,CC1,Ops,"{amount}",{cur}'


def reasons(*rows):
    clean, rej = ingest.validate_frame(frame(*rows), TODAY)
    return list(rej["reason"]), len(clean)


def test_good_row_passes_and_keeps_leading_zeros():
    clean, rej = ingest.validate_frame(frame(good()), TODAY)
    assert len(rej) == 0 and clean.loc[0, "supplier_id"] == "0042" and clean.loc[0, "amount"] == "100.50"
    assert clean.loc[0, "invoice_date"] == datetime.date(2025, 1, 31)


def test_optional_columns_become_null():
    clean, _ = ingest.validate_frame(frame(good()), TODAY)
    assert clean.loc[0, "country"] is None and clean.loc[0, "category"] is None


@pytest.mark.parametrize("amount", ["abc", "1,000.00", "1.234", "1e5", "NaN", "inf", "", "12 000", "--5", "1.", ".5"])
def test_bad_amounts_are_refused(amount):
    r, n = reasons(good(amount=amount))
    assert n == 0 and r and "amount" in r[0]


def test_zero_amount_refused_negative_credit_note_accepted():
    assert reasons(good(amount="0.00")) == (["amount is zero"], 0)
    assert reasons(good(amount="-250.00")) == ([], 1)


@pytest.mark.parametrize("date", ["2025-02-30", "31/01/2025", "2025-1-5", "yesterday", "", "20250131"])
def test_bad_dates_refused(date):
    r, n = reasons(good(date=date))
    assert n == 0 and r


def test_future_date_refused_but_tomorrow_tolerated_for_time_zones():
    assert reasons(good(date="2025-07-01"))[0] == ["invoice_date is in the future"]
    assert reasons(good(date="2025-06-16")) == ([], 1)


@pytest.mark.parametrize("cur", ["eur", "EURO", "E1R", "", "€"])
def test_bad_currency_refused(cur):
    assert reasons(good(cur=cur))[1] == 0


def test_missing_required_values_refused():
    assert reasons("A1,2025-01-31,,Acme,CC1,Ops,5.00,EUR") == (["missing supplier_id"], 0)
    assert reasons(",2025-01-31,S1,Acme,CC1,Ops,5.00,EUR") == (["missing invoice_id"], 0)


def test_duplicate_ids_in_file_later_row_wins():
    clean, rej = ingest.validate_frame(frame(good("A1", amount="1.00"), good("A2"), good("A1", amount="2.00")), TODAY)
    assert sorted(clean["invoice_id"]) == ["A1", "A2"]
    assert clean.set_index("invoice_id").loc["A1", "amount"] == "2.00"
    assert list(rej["source_row"]) == [2] and "duplicate" in rej.loc[0, "reason"]


def test_rejected_rows_carry_file_line_numbers():
    _, rej = ingest.validate_frame(frame(good("A1"), good("A2", amount="x"), good("A3")), TODAY)
    assert list(rej["source_row"]) == [3] and list(rej["invoice_id"]) == ["A2"]


def test_missing_column_and_empty_file_are_schema_errors_not_row_errors():
    with pytest.raises(ingest.SchemaError):
        ingest.validate_frame(frame(good(), header=HEADER.replace(",currency", "")), TODAY)
    with pytest.raises(ingest.SchemaError):
        ingest.validate_frame(frame(), TODAY)


def test_whitespace_is_trimmed():
    clean, rej = ingest.validate_frame(frame("  A1 , 2025-01-31 , 0042 ,Acme,CC1,Ops, 100.50 , EUR "), TODAY)
    assert len(rej) == 0 and clean.loc[0, "invoice_id"] == "A1" and clean.loc[0, "currency"] == "EUR"


def test_read_source_does_not_guess_types(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text(HEADER + "\n007,2025-01-31,0042,NA,CC1,Ops,100.50,EUR\n", encoding="utf-8-sig")
    df = ingest.read_source(p)
    assert df.loc[0, "invoice_id"] == "007" and df.loc[0, "supplier_name"] == "NA"
