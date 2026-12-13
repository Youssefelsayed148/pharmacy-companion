import { useState, type FormEvent } from "react";
import { Field, primaryBtn } from "../components/Field";
import { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { getLang, s, setLang } from "../strings";

/** Shown when nobody is signed in. The URL is not changed, so after signing in the person is on the page they asked for. */
export function Login() {
  const { login, ended } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try { await login(username.trim(), password); }
    catch (x) {
      setErr(x instanceof ApiError ? (x.status === 429 ? s.auth.tooMany : x.status === 401 ? s.auth.wrongLogin : s.auth.loginFailed) : s.auth.loginFailed);
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-dvh place-items-center bg-bg p-4 text-text">
      <main id="main" className="fade-up w-full max-w-sm rounded-[18px] border border-line bg-surface p-6 shadow-card">
        <div className="mb-5 flex items-center justify-between gap-3">
          <div><div className="text-lg font-extrabold">{s.appName}</div><div className="text-xs text-muted">{s.appTagline}</div></div>
          <button type="button" onClick={() => setLang(getLang() === "ar" ? "en" : "ar")} aria-label={s.langSwitchTo} lang={getLang() === "ar" ? "en" : "ar"}
            className="grid h-10 min-w-10 place-items-center rounded-xl border border-line bg-surface px-2.5 text-sm font-semibold hover:bg-surface2">{s.langTargetName}</button>
        </div>
        <h1 className="text-2xl font-extrabold tracking-tight">{s.auth.loginTitle}</h1>
        <p className="mt-1.5 text-sm text-muted">{s.auth.loginIntro}</p>
        {ended ? <p role="status" className="mt-3 rounded-xl bg-warn-bg p-3 text-[13px] text-warn">{s.auth.sessionEnded}</p> : null}
        <form onSubmit={submit} className="mt-5 flex flex-col gap-3.5">
          <Field id="login-user" label={s.auth.username} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required autoFocus />
          <Field id="login-pass" label={s.auth.password} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger">{err}</p> : null}
          <button type="submit" disabled={busy || !username || !password} className={primaryBtn}>{busy ? s.auth.signingIn : s.auth.signIn}</button>
        </form>
      </main>
    </div>
  );
}
