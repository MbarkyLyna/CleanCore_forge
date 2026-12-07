"""The same business rule lives in JavaScript (CAP) and ABAP. Fail loudly if the numbers drift apart."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def abap_constants():
    text = (ROOT / "abap/src/zcl_invoice_rules.clas.abap").read_text(encoding="utf-8")
    currency = re.search(r"CONSTANTS c_currency TYPE string VALUE '([A-Z]{3})'", text).group(1)
    limit = re.search(r"CONSTANTS c_senior_limit TYPE ty_amount VALUE ([\d.]+)\.", text).group(1)
    return currency, float(limit)


def cap_limits():
    pkg = json.loads((ROOT / "cap-app/package.json").read_text(encoding="utf-8"))
    return pkg["cds"]["approval"]["limits"]


def test_abap_and_cap_have_the_same_limit_for_the_same_currencies():
    currency, limit = abap_constants()
    assert cap_limits() == {currency: limit}, (
        "CAP limits and ABAP constants differ: add the currency to zcl_invoice_rules (has_limit) or remove it from "
        "cds.approval.limits")


def test_every_abap_unit_test_class_method_is_declared_and_implemented():
    text = (ROOT / "abap/src/zcl_invoice_rules.clas.testclasses.abap").read_text(encoding="utf-8")
    declared = set(re.findall(r"METHODS (\w+) FOR TESTING", text))
    implemented = set(re.findall(r"METHOD (\w+)\.", text))
    assert declared and declared <= implemented
