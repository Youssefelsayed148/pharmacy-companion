import { assistant } from "./assistant";
import { common } from "./common";
import { expiry } from "./expiry";
import { home } from "./home";
import { orders } from "./orders";
import { palette } from "./palette";
import { report } from "./report";
import { stock } from "./stock";

export const s = { ...common, assistant, palette, home, expiry, orders, stock, report };
export type Strings = typeof s;
