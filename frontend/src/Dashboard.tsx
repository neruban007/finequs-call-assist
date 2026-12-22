import { useEffect, useState, useRef } from "react";
import {
  CalendarDays,
  LogOut,
  History,
  RefreshCw,
  Headset,
} from "lucide-react";
import {
  api,
  ApiError,
  dateIST,
  interest,
  money,
  outcomes,
  type Metrics,
  type Row,
  type Call,
  type Payload,
} from "./api";
import { Avatar, Badge, Queue, Reason, Stats, type Lists } from "./Queue";
import { ThemeToggle } from "./ThemeToggle";
import { CallForm } from "./CallForm";

export function Brand() {
  return (
    <div className="brand">
      <span>
        <Headset size={22} />
      </span>
      <strong>Finequs</strong> Call Assist
    </div>
  );
}
import { Button } from "./components/ui/button";

async function load() {
  const [{ leads }, metrics] = await Promise.all([api.leads(), api.metrics()]);
  return {
    lists: {
      queue: leads.filter((row) => row.actionable),
      scheduled: leads.filter((row) => !row.actionable && !row.read_only),
      excluded: leads.filter((row) => row.read_only),
    },
    metrics,
  };
}
function Timeline({ id }: { id: string }) {
  const [calls, setCalls] = useState<Call[]>();
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    if (!error)
      api
        .history(id)
        .then((data) => {
          if (active) setCalls(data.calls);
        })
        .catch(() => {
          if (active) setError(true);
        });
    return () => {
      active = false;
    };
  }, [id, error]);
  return (
    <section className="timeline">
      <h2>
        <History />
        Call history
      </h2>
      {error ? (
        <Button variant="outline" onClick={() => setError(false)}>
          Retry history
        </Button>
      ) : !calls ? (
        "Loading history…"
      ) : !calls.length ? (
        "No previous calls."
      ) : (
        calls.map((c) => (
          <article key={c.id}>
            <div className="flex flex-wrap justify-between gap-1">
              <strong>{outcomes[c.outcome]}</strong>
              <time>{dateIST(c.created_at)} IST</time>
            </div>
            <p>{c.rough_notes}</p>
            {c.summary && <p>Summary · {c.summary}</p>}
            {c.next_action && <p>Next action · {c.next_action}</p>}
            {c.follow_up_at && <p>Follow-up · {dateIST(c.follow_up_at)} IST</p>}
            <small>
              {interest[c.interest_level]} interest{" "}
              {c.opted_out ? " · Opted out" : ""}
            </small>
          </article>
        ))
      )}
    </section>
  );
}

type Data = { lists: Lists; metrics: Metrics };
export function Dashboard({
  active,
  logout,
}: {
  active: boolean;
  logout: () => void;
}) {
  const [data, setData] = useState<Data>();
  const [selected, setSelected] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    if (dirty) setNotice("");
  }, [dirty]);
  const [revision, refresh] = useState(0);
  const [queueKey, resetQueue] = useState(0);
  const [pending, setPending] = useState<{ body: Payload; next: boolean }>();
  const [unconfirmed, setUnconfirmed] = useState<{
    body: Payload;
    next: boolean;
  }>();
  const panel = useRef<HTMLElement>(null);
  const alert = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (error) alert.current?.scrollIntoView({ block: "nearest" });
  }, [error]);
  const lists = data?.lists;
  const row =
    lists &&
    Object.values(lists)
      .flat()
      .find((l) => l.id === selected);
  const excluded = lists?.excluded.some((l) => l.id === selected);
  const [now, tick] = useState(new Date());
  useEffect(() => {
    if (!active || busy) return;
    let live = true;
    let attempt = 0;
    let retry: number | undefined;
    function update() {
      const current = ++attempt;
      load()
        .then((result) => {
          if (!live || current !== attempt) return;
          setLoadError("");
          setData(result);
          setSelected((old) =>
            old === undefined ? (result.lists.queue[0]?.id ?? "") : old,
          );
          tick(new Date());
        })
        .catch((e) => {
          if (!live || current !== attempt || e.status === 401) return;
          if (current === 1) {
            retry = window.setTimeout(update, 500);
            return;
          }
          setLoadError(e.message);
        });
    }
    update();
    const timer = setInterval(update, 60000);
    return () => {
      live = false;
      clearInterval(timer);
      window.clearTimeout(retry);
    };
  }, [active, revision, busy]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function discard() {
    return !dirty || confirm("Discard the unsaved call for this lead?");
  }
  function choose(lead: Row) {
    if (selected !== lead.id) {
      if (!discard()) return;
      setDirty(false);
      setError("");
      setNotice("");
      setUnconfirmed(undefined);
      setSelected(lead.id);
    }
    panel.current?.scrollTo(0, 0);
    if (matchMedia("(max-width: 1000px)").matches)
      panel.current?.scrollIntoView();
  }
  async function save(body: Payload, next: boolean) {
    if (!row || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.save(row.id, body);
    } catch (e) {
      const err = e as ApiError;
      if (
        !err.status ||
        err.status >= 500 ||
        err.status === 200 ||
        err.status === 201
      ) {
        setUnconfirmed({ body, next });
        setError(
          "Save unconfirmed. Retry the same request to check it safely.",
        );
        setBusy(false);
        return;
      }
      if (err.status === 401 && unconfirmed) {
        setError("Sign in again and retry the unconfirmed save.");
        setBusy(false);
        return;
      }
      setUnconfirmed(undefined);
      setError(
        err.status === 409
          ? "Lead changed. Review the latest history before saving again."
          : err.message,
      );
      setBusy(false);
      return;
    }
    setDirty(false);
    setUnconfirmed(undefined);
    setNotice("Call saved for " + row.name + ".");
    setPending({ body, next });
    refresh((k) => k + 1);
    setBusy(false);
    panel.current?.scrollTo(0, 0);
  }
  useEffect(() => {
    if (!pending || !row || row.version <= pending.body.expected_version)
      return;
    if (pending.next) {
      setSelected(lists?.queue.find((l) => l.id !== row.id)?.id ?? "");
      resetQueue((k) => k + 1);
    }
    setPending(undefined);
  }, [pending, row, lists]);
  const locked = busy || !!pending;
  return (
    <>
      <header>
        <div className="shell">
          <Brand />
          <div className="date">
            <CalendarDays />
            {dateIST(now, true)}
          </div>
          <ThemeToggle />
          <Button
            variant="ghost"
            disabled={locked}
            onClick={async () => {
              if (!discard()) return;
              setBusy(true);
              try {
                await api.logout();
                logout();
              } catch (e) {
                setError((e as Error).message);
                setBusy(false);
              }
            }}
          >
            <LogOut />
            Logout
          </Button>
        </div>
      </header>
      <main className="shell workspace">
        {data && <Stats metrics={data.metrics} />}
        {notice && (
          <div role="status">
            {notice}
            <button aria-label="Dismiss" onClick={() => setNotice("")}>
              ×
            </button>
          </div>
        )}
        {(error || loadError) && (
          <div ref={alert} role="alert">
            {error || loadError}{" "}
            <button
              disabled={busy}
              onClick={() => {
                if (unconfirmed) {
                  save(unconfirmed.body, unconfirmed.next);
                  return;
                }
                setError("");
                refresh((k) => k + 1);
              }}
            >
              <RefreshCw />
              {unconfirmed ? "Retry save" : "Refresh"}
            </button>
          </div>
        )}
        {!lists ? (
          !error && !loadError && <p className="empty">Loading leads…</p>
        ) : (
          <div className="panels">
            <Queue
              key={queueKey}
              lists={lists}
              busy={locked}
              selected={selected}
              choose={choose}
            />
            <section
              ref={panel}
              className="panel detail"
              aria-label="Lead details"
            >
              {row ? (
                <>
                  <div className="profile">
                    <div className="flex items-center gap-3">
                      <Avatar lead={row} />
                      <div className="grow">
                        <h1>{row.name}</h1>
                        <small>{row.masked_phone}</small>
                      </div>
                      <Badge lead={row} />
                    </div>
                    <dl>
                      {[
                        ["Loan amount", money(row.loan_amount_inr)],
                        ["Loan type", row.loan_type],
                        ["Source", row.source],
                        ["Interest", interest[row.interest_level]],
                      ].map(([k, v]) => (
                        <div key={k}>
                          <dt>{k}</dt>
                          <dd>{v}</dd>
                        </div>
                      ))}
                    </dl>
                    <Reason lead={row} />
                    {!row.follow_up_at && (
                      <small> · No follow-up scheduled</small>
                    )}
                  </div>
                  {pending ? (
                    <p className="empty">Refreshing lead…</p>
                  ) : excluded && !dirty ? (
                    <p className="empty">Opted out · History only</p>
                  ) : (
                    <CallForm
                      key={row.id}
                      lead={row}
                      busy={locked || !!excluded || !!unconfirmed}
                      mode={data.metrics.ai_mode}
                      dirty={setDirty}
                      save={save}
                    />
                  )}
                  <Timeline
                    id={row.id}
                    key={
                      row.id + ":" + row.version + ":" + revision + ":" + active
                    }
                  />
                </>
              ) : (
                <p className="empty">
                  Select a lead to view details and history.
                </p>
              )}
            </section>
          </div>
        )}
      </main>
    </>
  );
}
