"! ABAP Unit tests. FOR TESTING marks the class as a test; every FOR TESTING method is one test case.
"! setup runs before each test, so every test gets a fresh object under test (mo_cut).
CLASS ltcl_invoice_rules DEFINITION FINAL FOR TESTING DURATION SHORT RISK LEVEL HARMLESS.

  PRIVATE SECTION.
    DATA mo_cut TYPE REF TO zcl_invoice_rules.

    METHODS setup.
    METHODS open_invoice_is_approvable FOR TESTING.
    METHODS approved_invoice_is_closed FOR TESTING.
    METHODS rejected_invoice_is_closed FOR TESTING.
    METHODS zero_amount_is_not_approvable FOR TESTING.
    METHODS negative_amount_not_approvable FOR TESTING.
    METHODS unknown_currency_not_approvable FOR TESTING.
    METHODS below_limit_no_senior FOR TESTING.
    METHODS exact_limit_no_senior FOR TESTING.
    METHODS one_cent_above_needs_senior FOR TESTING.
    METHODS above_limit_needs_senior FOR TESTING.
    METHODS unknown_currency_needs_senior FOR TESTING.

ENDCLASS.

CLASS ltcl_invoice_rules IMPLEMENTATION.

  METHOD setup.
    CREATE OBJECT mo_cut.
  ENDMETHOD.

  METHOD open_invoice_is_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = 500 iv_currency = 'EUR' )
      exp = abap_true ).
  ENDMETHOD.

  METHOD approved_invoice_is_closed.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'APPROVED' iv_amount = 500 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD rejected_invoice_is_closed.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'REJECTED' iv_amount = 500 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD zero_amount_is_not_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = 0 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD negative_amount_not_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = -5 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD unknown_currency_not_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = 500 iv_currency = 'JPY' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD below_limit_no_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( iv_amount = 9999 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD exact_limit_no_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( iv_amount = 10000 iv_currency = 'EUR' )
      exp = abap_false ).
  ENDMETHOD.

  METHOD one_cent_above_needs_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( iv_amount = '10000.01' iv_currency = 'EUR' )
      exp = abap_true ).
  ENDMETHOD.

  METHOD above_limit_needs_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( iv_amount = 15800 iv_currency = 'EUR' )
      exp = abap_true ).
  ENDMETHOD.

  METHOD unknown_currency_needs_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( iv_amount = 1 iv_currency = 'JPY' )
      exp = abap_true ).
  ENDMETHOD.

ENDCLASS.
