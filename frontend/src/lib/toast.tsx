import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

const ToastContext = createContext<(message: string) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; message: string }[]>([]);
  const toast = useCallback((message: string) => {
    const id = Date.now() + Math.random();
    setItems((p) => [...p, { id, message }]);
    setTimeout(() => setItems((p) => p.filter((x) => x.id !== id)), 4000);
  }, []);
  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-24 z-[60] flex flex-col items-center gap-2 md:bottom-6">
        {items.map((i) => (
          <div key={i.id} className="fade-up pointer-events-auto rounded-xl border border-line bg-surface px-4 py-3 text-sm font-semibold text-text shadow-card">{i.message}</div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
