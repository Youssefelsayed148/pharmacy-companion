import { s } from "../strings";
import type { Role } from "../lib/types";
import type { FeatureName } from "../lib/features";

export interface NavItem { to: string; key: string; label: string; min: Role; feature?: FeatureName }
// Built at render time so the labels follow the chosen language.
export const mainNav = (): NavItem[] => [
  { to: "/", key: "home", label: s.nav.home, min: "cashier" },
  { to: "/expiry", key: "expiry", label: s.nav.expiry, min: "cashier", feature: "expiry" },
  { to: "/orders", key: "orders", label: s.nav.orders, min: "pharmacist", feature: "orders" },
  { to: "/stock", key: "stock", label: s.nav.stock, min: "cashier" },
  { to: "/report", key: "report", label: s.nav.report, min: "pharmacist", feature: "reports" },
  { to: "/tasks", key: "tasks", label: s.automation.nav, min: "pharmacist", feature: "tasks" },
];
export const moneyNav = (): NavItem[] => [
  { to: "/closing", key: "closing", label: s.nav.closing, min: "cashier", feature: "closing" },
  { to: "/credit", key: "credit", label: s.nav.credit, min: "pharmacist", feature: "credit" },
  { to: "/dues", key: "dues", label: s.nav.dues, min: "pharmacist", feature: "dues" },
];
export const adminNav = (): NavItem[] => [{ to: "/admin", key: "admin", label: s.nav.admin, min: "owner" }];
