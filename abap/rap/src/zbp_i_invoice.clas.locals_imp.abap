" Behavior handler. The business rules are NOT written here: they live in the plain class zcl_invoice_rules,
" which is unit-tested without the RAP framework.
"
" STATUS: written without access to an ABAP system. It has been parsed by abaplint at most, never activated or run.
"
" lcl_authorization is the seam for the SENIOR-APPROVER decision. It FAILS CLOSED: until the team wires it to a real
" authorization object / IAM business role, nobody can approve an invoice above the limit. Do not "fix" this by
" returning abap_true.
CLASS lcl_authorization DEFINITION FINAL.
  PUBLIC SECTION.
    METHODS is_senior_approver RETURNING VALUE(rv_result) TYPE abap_bool.
ENDCLASS.

CLASS lcl_authorization IMPLEMENTATION.
  METHOD is_senior_approver.
    rv_result = abap_false.   " TODO(team): replace by the real authorization check for your landscape
  ENDMETHOD.
ENDCLASS.

CLASS lhc_invoice DEFINITION INHERITING FROM cl_abap_behavior_handler.
  PRIVATE SECTION.
    METHODS approve_invoice FOR MODIFY
      IMPORTING keys FOR ACTION invoice~approveinvoice RESULT result.
    METHODS reject_invoice FOR MODIFY
      IMPORTING keys FOR ACTION invoice~rejectinvoice RESULT result.
    METHODS check_amount FOR VALIDATE ON SAVE
      IMPORTING keys FOR invoice~checkamount.
    METHODS set_open FOR DETERMINE ON MODIFY
      IMPORTING keys FOR invoice~setopen.
    METHODS get_instance_authorizations FOR INSTANCE AUTHORIZATION
      IMPORTING keys REQUEST requested_authorizations FOR invoice RESULT result.
ENDCLASS.

CLASS lhc_invoice IMPLEMENTATION.

  METHOD approve_invoice.
    DATA(lo_rules) = NEW zcl_invoice_rules( ).
    DATA(lo_auth) = NEW lcl_authorization( ).

    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      FIELDS ( status amount currency )
      WITH CORRESPONDING #( keys )
      RESULT DATA(invoices).

    LOOP AT invoices ASSIGNING FIELD-SYMBOL(<invoice>).
      IF lo_rules->is_approvable( iv_status   = <invoice>-status
                                  iv_amount   = <invoice>-amount
                                  iv_currency = <invoice>-currency ) = abap_false.
        APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
        APPEND VALUE #( %tky = <invoice>-%tky
                        %msg = new_message_with_text(
                                 severity = if_abap_behv_message=>severity-error
                                 text     = 'Invoice is not open, has no positive amount or has no limit for its currency' )
                      ) TO reported-invoice.
        CONTINUE.
      ENDIF.

      IF lo_rules->needs_senior_approval( iv_amount   = <invoice>-amount
                                          iv_currency = <invoice>-currency ) = abap_true
         AND lo_auth->is_senior_approver( ) = abap_false.
        APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
        APPEND VALUE #( %tky = <invoice>-%tky
                        %msg = new_message_with_text(
                                 severity = if_abap_behv_message=>severity-error
                                 text     = 'Amounts above the limit need a senior approver' )
                      ) TO reported-invoice.
        CONTINUE.
      ENDIF.

      MODIFY ENTITIES OF zi_invoice IN LOCAL MODE
        ENTITY invoice
        UPDATE FIELDS ( status )
        WITH VALUE #( ( %tky = <invoice>-%tky status = 'APPROVED' ) ).
    ENDLOOP.

    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      ALL FIELDS WITH CORRESPONDING #( keys )
      RESULT DATA(updated).
    result = VALUE #( FOR r IN updated ( %tky = r-%tky %param = r ) ).
  ENDMETHOD.

  METHOD reject_invoice.
    DATA(lo_rules) = NEW zcl_invoice_rules( ).

    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      FIELDS ( status )
      WITH CORRESPONDING #( keys )
      RESULT DATA(invoices).

    LOOP AT invoices ASSIGNING FIELD-SYMBOL(<invoice>).
      DATA(lv_reason) = condense( keys[ KEY entity %tky = <invoice>-%tky ]-%param-reason ).
      IF <invoice>-status <> 'OPEN' OR lv_reason IS INITIAL.
        APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
        APPEND VALUE #( %tky = <invoice>-%tky
                        %msg = new_message_with_text(
                                 severity = if_abap_behv_message=>severity-error
                                 text     = 'Only open invoices can be rejected, and a reason is required' )
                      ) TO reported-invoice.
        CONTINUE.
      ENDIF.

      MODIFY ENTITIES OF zi_invoice IN LOCAL MODE
        ENTITY invoice
        UPDATE FIELDS ( status decisionreason )
        WITH VALUE #( ( %tky = <invoice>-%tky status = 'REJECTED' decisionreason = lv_reason ) ).
    ENDLOOP.

    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      ALL FIELDS WITH CORRESPONDING #( keys )
      RESULT DATA(updated).
    result = VALUE #( FOR r IN updated ( %tky = r-%tky %param = r ) ).
  ENDMETHOD.

  METHOD check_amount.
    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      FIELDS ( amount currency )
      WITH CORRESPONDING #( keys )
      RESULT DATA(invoices).

    LOOP AT invoices ASSIGNING FIELD-SYMBOL(<invoice>) WHERE amount <= 0 OR currency IS INITIAL.
      APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
      APPEND VALUE #( %tky = <invoice>-%tky
                      %msg = new_message_with_text(
                               severity = if_abap_behv_message=>severity-error
                               text     = 'Amount must be positive and a currency is required' )
                    ) TO reported-invoice.
    ENDLOOP.
  ENDMETHOD.

  METHOD set_open.
    MODIFY ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      UPDATE FIELDS ( status )
      WITH VALUE #( FOR k IN keys ( %tky = k-%tky status = 'OPEN' ) ).
  ENDMETHOD.

  METHOD get_instance_authorizations.
    " Who may call approve/reject at all is decided by the IAM business role the team assigns.
    " Until that exists the framework default applies; the SENIOR rule is enforced in approve_invoice (fail closed).
  ENDMETHOD.

ENDCLASS.
