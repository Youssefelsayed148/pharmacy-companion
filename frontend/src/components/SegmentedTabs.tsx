import * as Tabs from "@radix-ui/react-tabs";
import type { ReactNode } from "react";
import { isRtl } from "../strings";

export interface TabDef { value: string; label: string; count?: number }

/** Segmented tabs (arrow keys move between tabs). The panel content is rendered once for the active tab. */
export function SegmentedTabs({ value, onChange, tabs, label, children }: {
  value: string; onChange: (v: string) => void; tabs: TabDef[]; label: string; children?: ReactNode;
}) {
  return (
    <Tabs.Root value={value} onValueChange={onChange} dir={isRtl() ? "rtl" : "ltr"}>
      <Tabs.List aria-label={label} className="inline-flex max-w-full flex-wrap gap-1 rounded-xl bg-surface2 p-1">
        {tabs.map((t) => (
          <Tabs.Trigger
            key={t.value} value={t.value}
            className="rounded-[9px] px-3.5 py-2 text-[13px] font-semibold text-muted data-[state=active]:bg-surface data-[state=active]:text-text data-[state=active]:shadow-card"
          >
            {t.label}{t.count !== undefined ? <span className="ms-1.5 tabular-nums">{t.count}</span> : null}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      <Tabs.Content value={value} className="mt-4 outline-offset-4">{children}</Tabs.Content>
    </Tabs.Root>
  );
}
