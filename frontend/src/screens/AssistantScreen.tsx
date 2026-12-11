import { AssistantPanel } from "../components/AssistantPanel";
import { s } from "../strings/en";

/** Phone tab: the assistant gets the whole screen. */
export function AssistantScreen() {
  return (
    <>
      <h1 className="sr-only">{s.assistant.title}</h1>
      <AssistantPanel className="mx-auto max-w-2xl" />
    </>
  );
}
