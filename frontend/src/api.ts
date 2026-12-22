export const statuses = {
  new: "New",
  contacted: "Contacted",
  callback: "Callback",
  no_answer: "No answer",
  not_interested: "Not interested",
  opted_out: "Opted out",
};
export const interest = {
  high: "High",
  medium: "Medium",
  low: "Low",
  unknown: "Unknown",
};
export const outcomes = {
  answered: "Answered",
  no_answer: "No answer",
  callback: "Call back",
  not_interested: "Not interested",
};
export type Interest = keyof typeof interest;
export type Outcome = keyof typeof outcomes;
export interface Lead {
  id: string;
  name: string;
  masked_phone: string;
  loan_type: string;
  loan_amount_inr: number;
  source: string;
  status: keyof typeof statuses;
  interest_level: Interest;
  opted_out: boolean;
  follow_up_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  last_contact_at: string | null;
}
export type Row = Lead & {
  actionable: boolean;
  read_only: boolean;
  ranking_reason: string;
};
export interface Fields {
  id: string;
  outcome: Outcome;
  rough_notes: string;
  interest_level: Interest;
  summary: string | null;
  next_action: string | null;
  follow_up_at: string | null;
  opted_out: boolean;
}
export type Payload = Fields & { expected_version: number };
export type Call = Fields & { lead_id: string; created_at: string };
export interface Metrics {
  ai_mode: string;
  total_leads: number;
  overdue_callbacks: number;
  callbacks_due_today: number;
  calls_logged_today: number;
}
export type Suggestion = Pick<
  Fields,
  "summary" | "next_action" | "follow_up_at"
> & {
  mode: "mock" | "real";
  interest_level: "hot" | "warm" | "cold" | "unknown";
};
let sessionGeneration = 0;
type Session = { authenticated: boolean };
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
async function request<T>(path: string, body?: object): Promise<T> {
  const generation = sessionGeneration;
  const response = await fetch("/api" + path, {
    method: body ? "POST" : "GET",
    credentials: "same-origin",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  }).catch(() => {
    throw new ApiError(0, "Connection failed. Check your network and retry.");
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) {
    if (
      response.status === 401 &&
      generation === sessionGeneration &&
      path != "/auth/login" &&
      path != "/auth/session"
    )
      window.dispatchEvent(new Event("expired"));
    throw new ApiError(
      response.status,
      result?.detail || "Server unavailable. Please retry.",
    );
  }
  if (path === "/auth/login" || path === "/auth/logout") sessionGeneration++;
  return result;
}
const leadPath = (id: string) => "/leads/" + encodeURIComponent(id);
export const api = {
  session: () => request<Session>("/auth/session"),
  login: (pin: string) => request<Session>("/auth/login", { pin }),
  logout: () => request<Session>("/auth/logout", {}),
  leads: () => request<{ leads: Row[] }>("/leads?view=all"),
  analyze: (outcome: Outcome, rough_notes: string) =>
    request<Suggestion>("/ai/analyze", { outcome, rough_notes }),
  metrics: () => request<Metrics>("/kpis"),
  history: (id: string) =>
    request<{ calls: Call[] }>(leadPath(id) + "/history"),
  save: (id: string, body: Payload) =>
    request<{ lead: Lead; call: Call }>(leadPath(id) + "/calls", body),
};
export const money = (amount: number) => "₹" + amount.toLocaleString("en-IN");
export const dateIST = (value: string | Date, header = false) =>
  new Date(value).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    ...(header
      ? { weekday: "short", year: "numeric" }
      : { hour: "numeric", minute: "2-digit", hour12: true }),
  });
