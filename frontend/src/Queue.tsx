import {
  Clock3,
  Search,
  ChevronRight,
  Users,
  CalendarClock,
  PhoneCall,
  AlarmClock,
} from "lucide-react";
import {
  dateIST,
  interest,
  money,
  statuses,
  type Metrics,
  type Row,
} from "./api";
import { useState } from "react";

export function Stats({ metrics }: { metrics: Metrics }) {
  return (
    <div className="stats">
      {(
        [
          ["Total leads", metrics.total_leads, Users, "blue"],
          ["Overdue callbacks", metrics.overdue_callbacks, AlarmClock, "red"],
          [
            "Callbacks due today",
            metrics.callbacks_due_today,
            CalendarClock,
            "amber",
          ],
          [
            "Calls logged today",
            metrics.calls_logged_today,
            PhoneCall,
            "green",
          ],
        ] as const
      ).map(([label, count, Icon, color]) => (
        <div className="panel stat" key={label}>
          <span className={"icon " + color}>
            <Icon size={22} />
          </span>
          <div>
            {label}
            <strong>{count}</strong>
          </div>
        </div>
      ))}
    </div>
  );
}
export function Avatar({ lead }: { lead: Row }) {
  return (
    <span
      className={
        "avatar " +
        ["blue", "green", "purple", "amber"][lead.name.charCodeAt(0) % 4]
      }
    >
      {lead.name
        .split(" ")
        .map((n) => n[0])
        .slice(0, 2)
        .join("")}
    </span>
  );
}
export function Badge({ lead }: { lead: Row }) {
  return (
    <span className={"badge " + lead.status}>{statuses[lead.status]}</span>
  );
}
export function Reason({ lead }: { lead: Row }) {
  return (
    <span
      className={
        "reason " + (lead.ranking_reason === "Callback overdue" ? "urgent" : "")
      }
    >
      <Clock3 size={14} />
      {lead.ranking_reason}
      {lead.follow_up_at && " · " + dateIST(lead.follow_up_at)}
    </span>
  );
}
export const tabs = {
  queue: "Lead queue",
  scheduled: "Upcoming",
  excluded: "Excluded",
};
export type View = keyof typeof tabs;
export type Lists = Record<View, Row[]>;
export function Queue({
  lists,
  selected,
  choose,
  busy,
}: {
  lists: Lists;
  selected?: string;
  choose: (lead: Row) => void;
  busy: boolean;
}) {
  const [view, setView] = useState<View>("queue");
  const [query, search] = useState("");
  const [status, setStatus] = useState("");
  const [level, setLevel] = useState("");
  const visible = lists[view].filter(
    (row) =>
      (!level || row.interest_level === level) &&
      (!status || row.status === status) &&
      (row.name + " " + row.source)
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  return (
    <section className="panel queue" aria-label="Leads">
      <nav>
        {(Object.keys(tabs) as View[]).map((key) => (
          <button
            key={key}
            aria-pressed={view === key}
            onClick={() => {
              setView(key);
              setStatus("");
              setLevel("");
              search("");
            }}
          >
            {tabs[key]} <span>{lists[key].length}</span>
          </button>
        ))}
      </nav>
      <div className="filters">
        <div className="relative">
          <Search className="prefix" />
          <input
            type="search"
            aria-label="Search leads"
            placeholder="Search leads…"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </div>
        <select
          aria-label="Filter status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">All statuses</option>
          {Object.entries(statuses)
            .filter(([key]) => lists[view].some((l) => l.status === key))
            .map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
        </select>
        <select
          aria-label="Filter interest"
          value={level}
          onChange={(e) => setLevel(e.target.value)}
        >
          <option value="">All interest</option>
          {Object.entries(interest).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      <div className="rows">
        {visible.map((row) => (
          <button
            key={row.id}
            disabled={busy}
            className="lead"
            aria-pressed={selected === row.id}
            onClick={() => choose(row)}
          >
            <Avatar lead={row} />
            <span className="person">
              <strong>{row.name}</strong>
              <small>{row.masked_phone}</small>
            </span>
            <span className="amount">
              <strong>{money(row.loan_amount_inr)}</strong>
              <small>{row.source}</small>
            </span>
            <span className="tags">
              <Badge lead={row} />
              <small>{interest[row.interest_level]} interest</small>
            </span>
            <Reason lead={row} />
            <ChevronRight className="chevron" />
          </button>
        ))}
        {!visible.length && (
          <p className="empty">
            {lists[view].length
              ? "No matching leads. Try another filter."
              : "No leads in this list."}
          </p>
        )}
      </div>
    </section>
  );
}
