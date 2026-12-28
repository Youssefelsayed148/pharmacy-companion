-- Fake legacy pharmacy schema. Deliberately messy names. Fake data only.
DROP TABLE IF EXISTS "tbl_PurchLines", "tbl_SalesLines", "tbl_Stock", "tbl_Batches", "tbl_Items", "tbl_Suppliers" CASCADE;

CREATE TABLE "tbl_Suppliers" (
  "SupID" integer PRIMARY KEY,
  "SupName" text NOT NULL,
  "LastMod" timestamp NOT NULL
);
CREATE TABLE "tbl_Items" (
  "ItemCode" integer PRIMARY KEY,
  "ItemNm" text NOT NULL,
  "SupID" integer,
  "MinQty" integer NOT NULL DEFAULT 0,
  "SellPrc" numeric(12,2) NOT NULL,
  "Barcode" text,
  "LastMod" timestamp NOT NULL
);
CREATE TABLE "tbl_Batches" (
  "BatchID" integer PRIMARY KEY,
  "ItemCode" integer NOT NULL,
  "BatchNo" text,
  "Exp_Dt" date NOT NULL,
  "QtyOnHand" integer NOT NULL,
  "CostPrc" numeric(12,2) NOT NULL,
  "LastMod" timestamp NOT NULL
);
CREATE TABLE "tbl_Stock" (
  "ItemCode" integer PRIMARY KEY,
  "QtyNow" integer NOT NULL,
  "LastMod" timestamp NOT NULL
);
CREATE TABLE "tbl_SalesLines" (
  "LineID" integer PRIMARY KEY,
  "InvNo" integer NOT NULL,
  "ItemCode" integer NOT NULL,
  "BatchID" integer,
  "Qty" integer NOT NULL,
  "UnitPrc" numeric(12,2) NOT NULL,
  "SaleDt" timestamp NOT NULL,
  "LastMod" timestamp NOT NULL
);
CREATE TABLE "tbl_PurchLines" (
  "PLineID" integer PRIMARY KEY,
  "PurNo" integer NOT NULL,
  "ItemCode" integer NOT NULL,
  "BatchID" integer,
  "SupID" integer,
  "Qty" integer NOT NULL,
  "UnitCost" numeric(12,2) NOT NULL,
  "PurDt" timestamp NOT NULL,
  "LastMod" timestamp NOT NULL
);
