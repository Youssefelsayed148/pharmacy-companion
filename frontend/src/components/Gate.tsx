import type { ReactNode } from "react";
import { useAuth } from "../lib/auth";
import type { Role } from "../lib/types";
import { NoAccess } from "./NoAccess";
import { useOn, type FeatureName } from "../lib/features";
import { s } from "../strings";

/** Shows the screen only for a role at or above `min`; otherwise the no-access page (also when someone types the URL). */
export function Gate({ min, feature, children }: { min: Role; feature?: FeatureName; children: ReactNode }) {
  const { can } = useAuth();
  const on = useOn();
  if (!can(min)) return <NoAccess />;
  if (!on(feature)) {
    return (
      <div role="status" className="mx-auto max-w-xl rounded-[18px] border border-line bg-surface p-6 shadow-card">
        <h1 className="text-xl font-bold">{s.source.offTitle}</h1>
        <p className="mt-2 text-sm text-muted">{s.source.offBody}</p>
      </div>
    );
  }
  return <>{children}</>;
}
