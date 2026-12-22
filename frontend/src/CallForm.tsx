import { useState, useEffect } from "react";
import {
  ArrowRight,
  PhoneCall,
  PhoneMissed,
  PhoneForwarded,
  Ban,
  Sparkles,
} from "lucide-react";
import {
  api,
  interest,
  outcomes,
  type Interest,
  type Outcome,
  type Payload,
  type Row,
} from "./api";
import { Button } from "./components/ui/button";

const icons = {
  answered: PhoneCall,
  no_answer: PhoneMissed,
  callback: PhoneForwarded,
  not_interested: Ban,
};
interface Review {
  summary: string;
  next_action: string;
  interest_level: Interest;
  date: string;
  time: string;
}
type Editor = { value: Review; edit: (patch: Partial<Review>) => void };

function TextFields({ value, edit }: Editor) {
  return (
    <>
      <label>
        One-line summary
        <input
          placeholder="Add a manual summary"
          maxLength={240}
          value={value.summary}
          onChange={(e) => edit({ summary: e.target.value })}
        />
      </label>
      <label>
        Suggested next action
        <input
          placeholder="Enter next action"
          maxLength={240}
          value={value.next_action}
          onChange={(e) => edit({ next_action: e.target.value })}
        />
      </label>
    </>
  );
}
function Schedule({
  value,
  edit,
  required,
  preview = false,
}: { required: boolean; preview?: boolean } & Editor) {
  return (
    <div className="schedule">
      <label>
        Follow-up date
        <input
          type="date"
          required={required}
          value={value.date}
          onChange={(e) => edit({ date: e.target.value })}
        />
      </label>
      <label>
        Time (IST)
        <input
          type="time"
          disabled={!value.date}
          required={!preview && !!value.date}
          value={value.time}
          onChange={(e) => edit({ time: e.target.value })}
        />
      </label>
    </div>
  );
}
const levels = {
  hot: "high",
  warm: "medium",
  cold: "low",
  unknown: "unknown",
} as const;

function AnalysisPanel({
  mode,
  outcome,
  notes,
  excluded,
  accept,
}: {
  mode: string;
  outcome?: Outcome;
  notes: string;
  excluded: boolean;
  accept: (review: Review, optOut: boolean) => void;
}) {
  const [draft, setDraft] = useState<Review>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const decline = draft?.next_action === "Do not contact" && !excluded;
  async function generate() {
    if (!outcome || !notes.trim()) {
      setError("Select an outcome and enter notes first.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await api.analyze(
        excluded ? "not_interested" : outcome,
        notes,
      );
      const local = result.follow_up_at
        ? new Date(Date.parse(result.follow_up_at) + 330 * 60000).toISOString()
        : "";
      setDraft({
        interest_level: levels[result.interest_level],
        summary: result.summary ?? "",
        next_action: result.next_action ?? "",
        date: local.slice(0, 10),
        time: local.slice(11, 16),
      });
    } catch (e) {
      setError((e as Error).message + " You can retry or save manually.");
    } finally {
      setLoading(false);
    }
  }
  function edit(patch: Partial<Review>) {
    if (draft) setDraft({ ...draft, ...patch });
  }
  return (
    <section className="review">
      <div className="flex items-center gap-2 font-semibold">
        <Sparkles />
        {mode === "mock" ? "Mock AI · Local preview" : "Gemini review"}
      </div>
      {!draft ? (
        <Button
          variant="outline"
          disabled={loading}
          className="mt-3 w-full"
          onClick={generate}
        >
          {loading ? "Analyzing…" : "Generate AI Suggestion"}
        </Button>
      ) : (
        <>
          <p className="mt-2">
            Check the suggestion before accepting. Saving without accepting
            ignores it.
          </p>
          {decline && (
            <p className="urgent">
              Accepting will check “Customer requested no further calls”. Verify
              the request before saving.
            </p>
          )}
          <TextFields value={draft} edit={edit} />
          <label>
            Suggested interest
            <select
              value={draft.interest_level}
              onChange={(e) =>
                edit({ interest_level: e.target.value as Interest })
              }
            >
              {Object.entries(levels).map(([name, key]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          {!excluded && !decline && (
            <Schedule value={draft} edit={edit} preview required={false} />
          )}
          <div className="actions mt-3">
            <Button variant="outline" onClick={() => setDraft(undefined)}>
              Discard
            </Button>
            <Button
              disabled={!!draft.date && !draft.time}
              onClick={() => {
                accept(draft, decline);
                setDraft(undefined);
              }}
            >
              {decline ? "Accept & mark opt-out" : "Accept suggestion"}
            </Button>
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
interface Props {
  lead: Row;
  busy: boolean;
  mode: string;
  dirty: (changed: boolean) => void;
  save: (body: Payload, next: boolean) => void;
}
export function CallForm({ lead, busy, dirty, save, mode }: Props) {
  const [outcome, select] = useState<Outcome>();
  const [notes, setNotes] = useState("");
  const [optOut, setOptOut] = useState(false);
  const [error, setError] = useState("");
  const [initial] = useState<Review>({
    interest_level: lead.interest_level,
    date: "",
    time: "09:00",
    summary: "",
    next_action: "",
  });
  const [value, setValue] = useState(initial);
  const changed = Boolean(
    outcome ||
    notes ||
    optOut ||
    value.summary ||
    value.next_action ||
    value.date ||
    value.interest_level !== initial.interest_level,
  );
  useEffect(() => dirty(changed), [changed, dirty]);
  const [id] = useState(() => crypto.randomUUID());
  const [version, setVersion] = useState(lead.version);
  useEffect(() => {
    if (version !== lead.version)
      setError("This lead changed. Review its latest history before saving.");
  }, [version, lead.version]);
  const excluded = outcome === "not_interested" || optOut;
  function edit(patch: Partial<Review>) {
    setValue({ ...value, ...patch });
  }
  return (
    <form
      onChange={() => {
        setError("");
      }}
      onSubmit={(e) => {
        e.preventDefault();
        if (!outcome) {
          setError("Select a call outcome.");
          return;
        }
        if (version !== lead.version) {
          if (
            !confirm(
              "The lead has changed. Save this draft against the latest version?",
            )
          )
            return;
          setVersion(lead.version);
        }
        const follow =
          excluded || !value.date
            ? null
            : value.date + "T" + value.time + ":00+05:30";
        if (follow && Date.parse(follow) <= Date.now()) {
          setError("Choose a future follow-up in IST.");
          return;
        }
        save(
          {
            id,
            expected_version: lead.version,
            outcome,
            rough_notes: notes,
            summary: value.summary || null,
            next_action: value.next_action || null,
            interest_level: value.interest_level,
            follow_up_at: follow,
            opted_out: optOut && outcome !== "not_interested",
          },
          (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") ===
            "next",
        );
      }}
    >
      <fieldset disabled={busy}>
        <legend>Call outcome</legend>
        <div className="options">
          {(Object.keys(outcomes) as Outcome[]).map((key) => {
            const Icon = icons[key];
            return (
              <label key={key}>
                <input
                  type="radio"
                  name="outcome"
                  value={key}
                  checked={key === outcome}
                  onChange={() => select(key)}
                />
                <Icon />
                {outcomes[key]}
              </label>
            );
          })}
        </div>
        <label>
          Rough notes
          <textarea
            rows={3}
            placeholder="Capture key points from the call…"
            maxLength={4000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <div className="review-fields">
          <label>
            Interest level
            <select
              value={value.interest_level}
              onChange={(e) =>
                edit({ interest_level: e.target.value as Interest })
              }
            >
              {Object.entries(interest).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {!excluded && (
            <Schedule
              value={value}
              edit={edit}
              required={outcome === "callback"}
            />
          )}
        </div>
        {outcome === "not_interested" ? (
          <p className="urgent">
            Saving will opt this lead out of future calls.
          </p>
        ) : (
          <label className="check">
            <input
              type="checkbox"
              checked={optOut}
              onChange={(e) => setOptOut(e.target.checked)}
            />
            Customer requested no further calls
          </label>
        )}
        <AnalysisPanel
          key={JSON.stringify([lead.id, lead.version, notes, outcome, optOut])}
          mode={mode}
          outcome={outcome}
          notes={notes}
          excluded={excluded}
          accept={(review, decline) => {
            if (decline) setOptOut(true);
            setValue({ ...review, time: review.time || "09:00" });
            setError("");
          }}
        />
        <details
          open={!!value.summary || !!value.next_action}
          className="manual"
        >
          <summary>Summary & next action</summary>
          <TextFields value={value} edit={edit} />
        </details>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <Button type="submit" variant="outline">
            Save Call
          </Button>
          <Button type="submit" value="next">
            {busy ? "Saving…" : "Save & Next Lead"} <ArrowRight />
          </Button>
        </div>
      </fieldset>
    </form>
  );
}
