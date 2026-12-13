import * as Dialog from "@radix-ui/react-dialog";
import { useState, type FormEvent } from "react";
import { ApiError, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useToast } from "../lib/toast";
import { s } from "../strings";
import { Field, ghostBtn, primaryBtn } from "./Field";
import { StatusChip } from "./StatusChip";

/** Top-bar account button: who is signed in, change password, sign out. */
export function UserMenu({ initials, pharmacy }: { initials: string; pharmacy: string }) {
  const { user, logout } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [cur, setCur] = useState(""); const [next, setNext] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (!user) return null;
  const name = user.display_name || user.username;

  const change = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    if (next.length < 10) { setErr(s.auth.passwordShort); return; }
    setBusy(true);
    try {
      await post("/auth/password", { current_password: cur, new_password: next });
      toast(s.auth.passwordChanged);
      setCur(""); setNext(""); setOpen(false);
    } catch (x) {
      setErr(x instanceof ApiError && x.status === 403 ? s.auth.passwordWrong : x instanceof ApiError && x.status === 422 ? s.auth.passwordShort : s.auth.passwordFailed);
    } finally { setBusy(false); }
  };

  return (
    <Dialog.Root open={open} onOpenChange={(o) => { setOpen(o); if (!o) { setErr(""); setCur(""); setNext(""); } }}>
      <Dialog.Trigger className="flex items-center gap-2.5 rounded-xl p-1 text-start hover:bg-surface2" aria-label={`${s.auth.userMenu}: ${name}`}>
        <span className="grid size-10 place-items-center rounded-full bg-brand text-sm font-bold text-onbrand" aria-hidden="true">{initials}</span>
        <span className="hidden text-[13px] leading-tight sm:block">
          <span className="block font-semibold">{name}</span>
          <span className="block text-muted">{pharmacy}</span>
        </span>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-in fixed inset-0 z-40 bg-scrim" />
        <Dialog.Content aria-describedby={undefined} className="fade-up fixed start-1/2 top-[10vh] z-50 w-[min(420px,calc(100vw-24px))] -translate-x-1/2 rounded-2xl border border-line bg-surface p-5 shadow-card rtl:translate-x-1/2">
          <Dialog.Title className="text-lg font-extrabold">{s.auth.userMenu}</Dialog.Title>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm">{s.auth.signedInAs(name)} <StatusChip tone="brand">{s.auth.roles[user.role]}</StatusChip></p>
          {!user.login_required ? <p className="mt-3 rounded-xl bg-warn-bg p-3 text-[13px] text-warn"><strong>{s.auth.loginOff}</strong> {s.auth.loginOffNote}</p> : (
            <form onSubmit={change} className="mt-4 flex flex-col gap-3">
              <h3 className="text-sm font-bold">{s.auth.changePassword}</h3>
              <Field id="pw-cur" label={s.auth.currentPassword} type="password" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" required />
              <Field id="pw-new" label={s.auth.newPassword} hint={s.auth.newPasswordHint} type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" required />
              {err ? <p role="alert" className="rounded-xl bg-danger-bg p-3 text-[13px] text-danger">{err}</p> : null}
              <button type="submit" disabled={busy} className={primaryBtn}>{s.auth.save}</button>
            </form>
          )}
          <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
            {user.login_required ? <button type="button" onClick={() => { setOpen(false); void logout(); }} className={ghostBtn}>{s.auth.logout}</button> : null}
            <Dialog.Close className={ghostBtn}>{s.close}</Dialog.Close>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
