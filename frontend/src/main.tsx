import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./App";
import { AuthProvider, useAuth } from "./lib/auth";
import { Login } from "./screens/Login";
import { LiveProvider } from "./lib/live";
import { ToastProvider } from "./lib/toast";
import { s, useLang } from "./strings";
import "./index.css";

/** Nothing but the login page is shown until the server confirms who is using the app. Live updates start only after sign in. */
function AuthGate() {
  const { user } = useAuth();
  if (user === undefined) return <div role="status" className="grid min-h-dvh place-items-center bg-bg text-muted">{s.auth.checking}</div>;
  if (user === null) return <Login />;
  return <LiveProvider><App /></LiveProvider>;
}

/** Strings are read at render time, so a language change remounts the screens (page state is not kept, the URL is). */
function LangRoot() {
  const lang = useLang();
  return (
    <BrowserRouter key={lang}>
      <ToastProvider>
        <AuthProvider>
          <AuthGate />
        </AuthProvider>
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
