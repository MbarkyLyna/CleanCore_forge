@AccessControl.authorizationCheck: #NOT_REQUIRED
@EndUserText.label: 'Supplier invoice (interface view)'
// CDS VIEW ENTITY = the data model layer of RAP. It selects from the transparent table zinvoice,
// whose definition is in abap/rap/ddic/zinvoice.tabl.astabldef (create it in ADT first).
define root view entity ZI_Invoice
  as select from zinvoice
{
  key invoice_id      as InvoiceId,
      supplier_id     as SupplierId,
      description     as Description,
      @Semantics.amount.currencyCode: 'Currency'
      amount          as Amount,
      currency        as Currency,
      status          as Status,
      decision_reason as DecisionReason,
      @Semantics.user.lastChangedBy: true
      last_changed_by as LastChangedBy,
      @Semantics.systemDateTime.lastChangedAt: true
      last_changed_at as LastChangedAt
}
