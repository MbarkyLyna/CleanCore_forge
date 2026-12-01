// Fiori elements annotations: they describe the UI declaratively (no UI code).
// `cds watch` offers a preview of this list page at /$fiori-preview/InvoiceService/Invoices.
using InvoiceService as service from '../srv/invoice-service';

annotate service.Invoices with @(
  UI.HeaderInfo      : { TypeName: 'Invoice', TypeNamePlural: 'Invoices', Title: { Value: ID } },
  UI.SelectionFields : [ supplier_ID, status ],
  UI.LineItem        : [
    { Value: ID,            Label: 'Invoice' },
    { Value: supplier.name, Label: 'Supplier' },
    { Value: description,   Label: 'Description' },
    { Value: amount,        Label: 'Amount' },
    { Value: currency,      Label: 'Currency' },
    { Value: status,        Label: 'Status' }
  ]
);
