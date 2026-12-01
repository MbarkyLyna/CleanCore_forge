// CDS = Core Data Services. This file is the DOMAIN MODEL: plain entities, no service logic.
// CAP turns it into SQLite tables (locally) or SAP HANA tables (on BTP) without code changes.
namespace cleancore.invoices;

entity Suppliers {
  key ID      : String(10);
      name    : String(100);
      country : String(2);
}

entity Invoices {
  key ID          : String(10);
      supplier    : Association to Suppliers;   // becomes the column supplier_ID
      description : String(200);
      amount      : Decimal(15, 2);
      currency    : String(3);
      status      : String(10) default 'OPEN';  // OPEN -> APPROVED | REJECTED
}
