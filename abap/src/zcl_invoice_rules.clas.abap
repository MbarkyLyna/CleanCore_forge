"! Approval rules for supplier invoices. Plain ABAP on purpose: no database, no RAP framework,
"! so abaplint can check it and the transpiler can run its unit tests on Node.js.
"! Same business rules as cap-app/srv/invoice-service.js.
CLASS zcl_invoice_rules DEFINITION PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    TYPES ty_amount TYPE p LENGTH 15 DECIMALS 2.

    "! Invoices above this amount need a senior approver.
    CONSTANTS c_senior_limit TYPE ty_amount VALUE 10000.

    "! An invoice can be approved or rejected only while it is OPEN and has a positive amount.
    METHODS is_approvable
      IMPORTING iv_status        TYPE string
                iv_amount        TYPE ty_amount
      RETURNING VALUE(rv_result) TYPE abap_bool.

    "! True if the amount is above the senior limit.
    METHODS needs_senior_approval
      IMPORTING iv_amount        TYPE ty_amount
      RETURNING VALUE(rv_result) TYPE abap_bool.

ENDCLASS.

CLASS zcl_invoice_rules IMPLEMENTATION.

  METHOD is_approvable.
    IF iv_status = 'OPEN' AND iv_amount > 0.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

  METHOD needs_senior_approval.
    IF iv_amount > c_senior_limit.
      rv_result = abap_true.
    ELSE.
      rv_result = abap_false.
    ENDIF.
  ENDMETHOD.

ENDCLASS.
