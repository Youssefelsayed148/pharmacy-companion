import { s } from "../strings";
import type { Role } from "../lib/types";

export interface NavItem { to: string; key: string; label: string; min: Role }
// Built at render time so the labels follow the chosen language.
export const mainNav = (): NavItem[] => [
  { to: "/", key: "home", label: s.nav.home, min: "cashier" },
  { to: "/expiry", key: "expiry", label: s.nav.expiry, min: "cashier" },
  { to: "/orders", key: "orders", label: s.nav.orders, min: "pharmacist" },
  { to: "/stock", key: "stock", label: s.nav.stock, min: "cashier" },
  { to: "/report", key: "report", label: s.nav.report, min: "pharmacist" },
];
export const moneyNav = (): NavItem[] => [
  { to: "/closing", key: "closing", label: s.nav.closing, min: "cashier" },
  { to: "/credit", key: "credit", label: s.nav.credit, min: "pharmacist" },
  { to: "/dues", key: "dues", label: s.nav.dues, min: "pharmacist" },
];
export const adminNav = (): NavItem[] => [{ to: "/admin", key: "admin", label: s.nav.admin, min: "owner" }];
