// FIRST DRAFT: this Arabic translation was written by an AI assistant and has NOT been reviewed by a native speaker.
// Have a native Arabic speaker (ideally a pharmacist) review wording and terminology before real use.
// Numbers stay Western digits and no currency is assumed. The shape is enforced by the Strings type from ../en.
import type { Strings } from "../en";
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

export const ar: Strings = { ...common, assistant, palette, home, expiry, orders, stock, report, closing, credit, dues, auth, admin, source, automation, system };
