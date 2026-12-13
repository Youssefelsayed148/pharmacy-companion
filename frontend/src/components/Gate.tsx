import type { ReactNode } from "react";
import { useAuth } from "../lib/auth";
import type { Role } from "../lib/types";
import { NoAccess } from "./NoAccess";

/** Shows the screen only for a role at or above `min`; otherwise the no-access page (also when someone types the URL). */
export function Gate({ min, children }: { min: Role; children: ReactNode }) {
  const { can } = useAuth();
  return can(min) ? <>{children}</> : <NoAccess />;
}
