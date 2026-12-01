" Skeleton of the behavior handler. It reuses the plain class zcl_invoice_rules, so the
" business rule is written once and unit-tested without the RAP framework.
CLASS lhc_invoice DEFINITION INHERITING FROM cl_abap_behavior_handler.
  PRIVATE SECTION.
    METHODS approve_invoice FOR MODIFY
      IMPORTING keys FOR ACTION invoice~approveinvoice RESULT result.
    METHODS reject_invoice FOR MODIFY
      IMPORTING keys FOR ACTION invoice~rejectinvoice RESULT result.
    METHODS check_amount FOR VALIDATE ON SAVE
      IMPORTING keys FOR invoice~checkamount.
    METHODS get_instance_authorizations FOR INSTANCE AUTHORIZATION
      IMPORTING keys REQUEST requested_authorizations FOR invoice RESULT result.
ENDCLASS.

CLASS lhc_invoice IMPLEMENTATION.

  METHOD approve_invoice.
    DATA(lo_rules) = NEW zcl_invoice_rules( ).

    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      FIELDS ( status amount )
      WITH CORRESPONDING #( keys )
      RESULT DATA(invoices).

    LOOP AT invoices ASSIGNING FIELD-SYMBOL(<invoice>).
      IF lo_rules->is_approvable( iv_status = <invoice>-status iv_amount = <invoice>-amount ) = abap_false.
        APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
      ELSE.
        MODIFY ENTITIES OF zi_invoice IN LOCAL MODE
          ENTITY invoice
          UPDATE FIELDS ( status )
          WITH VALUE #( ( %tky = <invoice>-%tky status = 'APPROVED' ) ).
      ENDIF.
    ENDLOOP.

    " TODO: return the updated rows in RESULT and add a message to REPORTED.
  ENDMETHOD.

  METHOD reject_invoice.
    " TODO: same shape as approve_invoice, with status = 'REJECTED'.
  ENDMETHOD.

  METHOD check_amount.
    READ ENTITIES OF zi_invoice IN LOCAL MODE
      ENTITY invoice
      FIELDS ( amount )
      WITH CORRESPONDING #( keys )
      RESULT DATA(invoices).

    LOOP AT invoices ASSIGNING FIELD-SYMBOL(<invoice>) WHERE amount <= 0.
      APPEND VALUE #( %tky = <invoice>-%tky ) TO failed-invoice.
    ENDLOOP.
  ENDMETHOD.

  METHOD get_instance_authorizations.
    " TODO: check the user's authorization (AUTHORITY-CHECK) per instance.
  ENDMETHOD.

ENDCLASS.
