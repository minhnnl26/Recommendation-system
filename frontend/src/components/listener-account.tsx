"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";
import { listenerAuth, listenerRequest } from "@/lib/listener";

export function ListenerAccount({ onSession }: { onSession: (session: Session | null) => void }) {
  const [session, setSession] = useState<Session | null>(null);
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const token = session?.access_token;

  useEffect(() => {
    const auth = listenerAuth();
    setConfigured(Boolean(auth));
    if (!auth) return;
    const { data } = auth.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      onSession(next);
    });
    return () => data.subscription.unsubscribe();
  }, [onSession]);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    void listenerRequest<{ display_name: string }>(token, "/profile", { signal: controller.signal })
      .then((response) => { if (!controller.signal.aborted) setDisplayName(response.display_name); })
      .catch((err: Error) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [token]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const auth = listenerAuth();
    if (!auth) return;
    const form = new FormData(event.currentTarget);
    const credentials = { email: String(form.get("email")), password: String(form.get("password")) };
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    setBusy(true);
    setMessage("");
    setError("");
    try {
      if (button?.value === "register") {
        const result = await auth.auth.signUp({ ...credentials, options: { emailRedirectTo: window.location.href } });
        if (result.error) throw result.error;
        if (!result.data.session) setMessage("Mở email xác nhận để hoàn tất đăng ký.");
      } else {
        const result = await auth.auth.signInWithPassword(credentials);
        if (result.error) throw result.error;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đăng nhập.");
    } finally {
      setBusy(false);
    }
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await listenerRequest(token, "/profile", { method: "PUT", body: { display_name: displayName } });
      setMessage("Đã lưu hồ sơ.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu hồ sơ.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setMessage("");
    setError("");
    const result = await listenerAuth()?.auth.signOut();
    if (result?.error) setError(result.error.message);
  }

  if (configured === null) return null;
  if (!configured) return <p className="state-panel">Đăng nhập khả dụng khi ứng dụng kết nối Supabase.</p>;

  return (
    <section aria-label="Tài khoản" className="state-panel">
      <h2>Tài khoản</h2>
      {session ? (
        <form className="search-form" onSubmit={saveProfile}>
          <label htmlFor="listener-name">Tên hiển thị</label>
          <div className="search-controls">
            <input id="listener-name" type="text" maxLength={80} required value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
            <button disabled={busy} type="submit">Lưu</button>
            <button type="button" onClick={() => void signOut()}>Đăng xuất</button>
          </div>
        </form>
      ) : (
        <form className="search-form" onSubmit={signIn}>
          <label htmlFor="listener-email">Email</label>
          <input id="listener-email" name="email" type="email" autoComplete="email" required />
          <label htmlFor="listener-password">Mật khẩu</label>
          <input id="listener-password" name="password" type="password" autoComplete="current-password" required />
          <div className="search-controls">
            <button disabled={busy} value="signin" type="submit">Đăng nhập</button>
            <button disabled={busy} value="register" type="submit">Đăng ký</button>
          </div>
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
