// DOMAIN MODEL. Plain entities, no service logic.
// `managed` adds createdAt/createdBy/modifiedAt/modifiedBy, filled by the framework from the
// authenticated user, so every row carries who touched it and when.
using { managed } from '@sap/cds/common';
namespace cleancore.invoices;

type InvoiceStatus : String(10) enum { OPEN; APPROVED; REJECTED; }

entity Suppliers : managed {
  key ID      : String(10);
      name    : String(100);
      country : String(2);
}

entity Invoices : managed {
  key ID             : String(20);                       // document number in the source system
      supplier       : Association to Suppliers;         // becomes the column supplier_ID
      description    : String(200);
      amount         : Decimal(15, 2);                   // must be > 0, validated in the service
      currency       : String(3);                        // ISO 4217; approval limits are per currency
      status         : InvoiceStatus default #OPEN;      // OPEN -> APPROVED | REJECTED, never back
      decidedBy      : String(255);                      // who approved/rejected
      decidedAt      : Timestamp;                        // when
      decisionReason : String(500);                      // mandatory for rejections
}
