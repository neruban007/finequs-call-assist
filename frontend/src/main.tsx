import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ArrowRight, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { api, ApiError } from "./api";
import { Button } from "./components/ui/button";
import { ThemeToggle } from "./ThemeToggle";
import { Dashboard, Brand } from "./Dashboard";
import "@fontsource-variable/inter";
import "./styles.css";

function Login({
  expired,
  complete,
}: {
  expired: boolean;
  complete: () => void;
}) {
  const [visible, show] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <main className="login">
      <form
        className="panel"
        onSubmit={async (event) => {
          event.preventDefault();
          const pin = event.currentTarget.elements.namedItem(
            "pin",
          ) as HTMLInputElement;
          if (busy) return;
          setBusy(true);
          setError("");
          try {
            await api.login(pin.value);
            await api.session();
            complete();
          } catch (e) {
            setError((e as Error).message);
            pin.value = "";
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="flex items-center justify-between">
          <Brand />
          <ThemeToggle />
        </div>
        <h1>Sign in</h1>
        <p>
          {expired
            ? "Session expired. Sign in to resume your work."
            : "Enter your PIN to access your call queue."}
        </p>
        <label htmlFor="pin">PIN</label>
        <div className="relative">
          <LockKeyhole className="prefix" />
          <input
            id="pin"
            name="pin"
            type={visible ? "text" : "password"}
            autoFocus
            required
            maxLength={128}
            autoComplete="off"
            placeholder="Enter PIN"
          />
          <button
            type="button"
            className="eye"
            aria-label={visible ? "Hide PIN" : "Show PIN"}
            onClick={() => show(!visible)}
          >
            {visible ? <EyeOff /> : <Eye />}
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        <Button className="w-full mt-5 h-11" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Log in"}
          <ArrowRight />
        </Button>
      </form>
    </main>
  );
}

function App() {
  const [state, setState] = useState<
    "loading" | "login" | "ready" | "expired" | "error"
  >("loading");
  useEffect(() => {
    const expire = () => setState((s) => (s === "ready" ? "expired" : s));
    window.addEventListener("expired", expire);
    api
      .session()
      .then(() => setState("ready"))
      .catch((e) =>
        setState(e instanceof ApiError && e.status === 401 ? "login" : "error"),
      );
    return () => window.removeEventListener("expired", expire);
  }, []);
  if (state === "loading")
    return <main className="login">Checking session…</main>;
  if (state === "error")
    return (
      <main className="login">
        <Button onClick={() => location.reload()}>Retry connection</Button>
      </main>
    );
  return (
    <>
      {state !== "ready" && (
        <Login
          expired={state === "expired"}
          complete={() => setState("ready")}
        />
      )}
      {state !== "login" && (
        <div hidden={state !== "ready"}>
          <Dashboard
            active={state === "ready"}
            logout={() => setState("login")}
          />
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
