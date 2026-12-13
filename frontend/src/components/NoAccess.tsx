import { Link } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { s } from "../strings";

/** What shows instead of a screen the role may not use: what is wrong, why, and what to do. */
export function NoAccess() {
  const { user } = useAuth();
  const role = user ? s.auth.roles[user.role] : "";
  return (
    <section aria-labelledby="noaccess-h" className="mx-auto mt-10 max-w-lg rounded-[18px] border border-line bg-surface p-6 shadow-card">
      <h1 id="noaccess-h" className="text-xl font-extrabold">{s.auth.noAccessTitle}</h1>
      <p className="mt-2 text-[15px]">{s.auth.noAccessWhy(role)}</p>
      <p className="mt-2 text-[15px] text-muted">{s.auth.noAccessAction}</p>
      <Link to="/" className="mt-4 inline-flex min-h-11 items-center rounded-xl bg-brand px-[18px] text-sm font-bold text-onbrand">{s.auth.noAccessHome}</Link>
    </section>
  );
}
