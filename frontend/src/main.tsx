import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./App";
import { LiveProvider } from "./lib/live";
import { ToastProvider } from "./lib/toast";
import { useLang } from "./strings";
import "./index.css";

/** Strings are read at render time, so a language change remounts the screens (page state is not kept, the URL is). */
function LangRoot() {
  const lang = useLang();
  return (
    <BrowserRouter key={lang}>
      <ToastProvider>
        <LiveProvider>
          <App />
        </LiveProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, retry: 1, refetchOnWindowFocus: true } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LangRoot />
    </QueryClientProvider>
  </StrictMode>,
);
