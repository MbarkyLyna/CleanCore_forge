@AccessControl.authorizationCheck: #NOT_REQUIRED
@EndUserText.label: 'Supplier invoice (interface view)'
// CDS VIEW ENTITY = the data model layer of RAP. It selects from a database table
// (zinvoice, a transparent table that would be created in ADT; it is not part of this repo).
define root view entity ZI_Invoice
  as select from zinvoice
{
  key invoice_id  as InvoiceId,
      supplier_id as SupplierId,
      description as Description,
      amount      as Amount,
      currency    as Currency,
      status      as Status
}
