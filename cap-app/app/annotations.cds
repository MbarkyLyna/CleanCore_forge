// Fiori elements annotations (declarative UI). `cds watch` previews them at /$fiori-preview/InvoiceService/Invoices.
using InvoiceService as service from '../srv/invoice-service';

annotate service.Invoices with @(
  UI.HeaderInfo      : { TypeName: 'Invoice', TypeNamePlural: 'Invoices', Title: { Value: ID } },
  UI.SelectionFields : [ supplier_ID, status, currency ],
  UI.LineItem        : [
    { Value: ID,            Label: 'Invoice' },
    { Value: supplier.name, Label: 'Supplier' },
    { Value: description,   Label: 'Description' },
    { Value: amount,        Label: 'Amount' },
    { Value: currency,      Label: 'Currency' },
    { Value: status,        Label: 'Status' },
    { $Type: 'UI.DataFieldForAction', Action: 'InvoiceService.approveInvoice', Label: 'Approve' },
    { $Type: 'UI.DataFieldForAction', Action: 'InvoiceService.rejectInvoice',  Label: 'Reject' }
  ],
  UI.Identification  : [
    { $Type: 'UI.DataFieldForAction', Action: 'InvoiceService.approveInvoice', Label: 'Approve' },
    { $Type: 'UI.DataFieldForAction', Action: 'InvoiceService.rejectInvoice',  Label: 'Reject' }
  ],
  UI.FieldGroup #Decision : { Data: [
    { Value: decidedBy,      Label: 'Decided by' },
    { Value: decidedAt,      Label: 'Decided at' },
    { Value: decisionReason, Label: 'Reason' }
  ]},
  UI.Facets : [
    { $Type: 'UI.ReferenceFacet', Label: 'Decision', Target: '@UI.FieldGroup#Decision' }
  ]
);
