"! Approval rules for supplier invoices. Plain ABAP on purpose: no database, no RAP framework,
"! so abaplint can check it and the transpiler can run its unit tests on Node.js.
"! Same business rules as cap-app/srv/lib/rules.js; checker/tests/test_rule_parity.py fails if the limits drift apart.
CLASS zcl_invoice_rules DEFINITION PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    TYPES ty_amount TYPE p LENGTH 15 DECIMALS 2.

    "! The only currency with a configured limit. Any other currency has NO limit and cannot be approved.
    CONSTANTS c_currency TYPE string VALUE 'EUR'.

    "! Invoices above this amount (in c_currency) need a senior approver.
    CONSTANTS c_senior_limit TYPE ty_amount VALUE 10000.

    "! True if an approval limit is configured for the currency.
    METHODS has_limit
      IMPORTING iv_currency      TYPE string
      RETURNING VALUE(rv_result) TYPE abap_bool.

    "! Approvable only while OPEN, with a positive amount and a currency that has a limit.
    METHODS is_approvable
      IMPORTING iv_status        TYPE string
                iv_amount        TYPE ty_amount
                iv_currency      TYPE string
      RETURNING VALUE(rv_result) TYPE abap_bool.

    "! True if the amount is above the senior limit. A currency without a limit counts as needing one (fail closed).
    METHODS needs_senior_approval
      IMPORTING iv_amount        TYPE ty_amount
                iv_currency      TYPE string
      RETURNING VALUE(rv_result) TYPE abap_bool.

ENDCLASS.

CLASS zcl_invoice_rules IMPLEMENTATION.

  METHOD has_limit.
    IF iv_currency = c_currency.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

  METHOD is_approvable.
    IF iv_status = 'OPEN' AND iv_amount > 0 AND has_limit( iv_currency ) = abap_true.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

  METHOD needs_senior_approval.
    IF has_limit( iv_currency ) = abap_false OR iv_amount > c_senior_limit.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

ENDCLASS.
