import { useState } from "react";
import { Drafts } from "../components/Drafts";
import { SegmentedTabs } from "../components/SegmentedTabs";
import { AddTask, TaskList } from "../components/TasksPanel";
import type { TaskRow } from "../lib/automation";
import { s } from "../strings";

const STATES: TaskRow["status"][] = ["open", "done", "cancelled"];

export function Tasks() {
  const [status, setStatus] = useState<TaskRow["status"]>("open");
  return (
    <div className="mx-auto flex max-w-[900px] flex-col gap-5">
      <div>
        <h1 className="text-[28px] font-extrabold tracking-tight">{s.automation.title}</h1>
        <p className="mt-1 text-sm text-muted">{s.automation.intro}</p>
      </div>
      <Drafts />
      <SegmentedTabs value={status} onChange={(v) => setStatus(v as TaskRow["status"])} label={s.automation.filterLabel} tabs={STATES.map((v) => ({ value: v, label: s.automation.states[v] }))}>
        <TaskList status={status} />
      </SegmentedTabs>
      <AddTask />
    </div>
  );
}
