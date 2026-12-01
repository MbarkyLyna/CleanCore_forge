"! ABAP Unit tests. FOR TESTING marks the class as a test; every FOR TESTING method is one test case.
"! setup runs before each test, so every test gets a fresh object under test (mo_cut).
CLASS ltcl_invoice_rules DEFINITION FINAL FOR TESTING DURATION SHORT RISK LEVEL HARMLESS.

  PRIVATE SECTION.
    DATA mo_cut TYPE REF TO zcl_invoice_rules.

    METHODS setup.
    METHODS open_invoice_is_approvable FOR TESTING.
    METHODS approved_invoice_is_closed FOR TESTING.
    METHODS zero_amount_is_not_approvable FOR TESTING.
    METHODS below_limit_no_senior FOR TESTING.
    METHODS exact_limit_no_senior FOR TESTING.
    METHODS above_limit_needs_senior FOR TESTING.

ENDCLASS.

CLASS ltcl_invoice_rules IMPLEMENTATION.

  METHOD setup.
    CREATE OBJECT mo_cut.
  ENDMETHOD.

  METHOD open_invoice_is_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = 500 )
      exp = abap_true ).
  ENDMETHOD.

  METHOD approved_invoice_is_closed.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'APPROVED' iv_amount = 500 )
      exp = abap_false ).
  ENDMETHOD.

  METHOD zero_amount_is_not_approvable.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->is_approvable( iv_status = 'OPEN' iv_amount = 0 )
      exp = abap_false ).
  ENDMETHOD.

  METHOD below_limit_no_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( 9999 )
      exp = abap_false ).
  ENDMETHOD.

  METHOD exact_limit_no_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( 10000 )
      exp = abap_false ).
  ENDMETHOD.

  METHOD above_limit_needs_senior.
    cl_abap_unit_assert=>assert_equals(
      act = mo_cut->needs_senior_approval( 15800 )
      exp = abap_true ).
  ENDMETHOD.

ENDCLASS.
