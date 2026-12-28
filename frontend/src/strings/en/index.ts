import { admin } from "./admin";
import { assistant } from "./assistant";
import { auth } from "./auth";
import { automation } from "./automation";
import { closing } from "./closing";
import { common } from "./common";
import { credit } from "./credit";
import { dues } from "./dues";
import { expiry } from "./expiry";
import { home } from "./home";
import { orders } from "./orders";
import { palette } from "./palette";
import { report } from "./report";
import { source } from "./source";
import { stock } from "./stock";
import { system } from "./system";

export const en = { ...common, assistant, palette, home, expiry, orders, stock, report, closing, credit, dues, auth, admin, source, automation, system };
export type Strings = typeof en;
