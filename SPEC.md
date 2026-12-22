# Finequs Call Assist — product specification

## 1. Purpose and scope

Help one telecaller managing fictional loan leads decide whom to contact next, record each interaction, and retain notes and callback commitments. The evaluation weights guide priorities: working core and reliability 35%, usability and product judgement 25%, engineering quality and security 20%, AI integration and reasoning 10%, clarity and ownership 10%.

Deliver a single-screen queue and call logging workflow. Include Save & Next Lead as the optional improvement. Actual telephony, loan processing, signup, multi-user roles, and additional analytics are outside scope.

## 2. Architecture

| Layer | Technology and responsibility |
| --- | --- |
| UI | React, Vite, TypeScript, Tailwind CSS, shadcn/ui, Lucide React; dashboard, drafts, filters and review |
| HTTP API | Python 3.12, FastAPI, Pydantic; validation, authentication, serialization and error handling |
| Domain | Call outcomes, state transitions, ranking, follow-up rules and AI suggestion validation |
| Storage | Boto3/DynamoDB in AWS; persistent SQLite locally with matching semantics |
| AI | Server-side Google Gemini API; optional structured suggestions |
| Hosting | AWS SAM, Lambda, Mangum, Lambda Function URL; API under `/api` and production frontend on the same origin |
| Quality | Pytest, ESLint, Vite production build, CodeRabbit CLI, Git |

Local development may use Vite's API proxy to keep browser requests same-origin. Local storage must be usable without AWS credentials. The backend serves the production frontend, including SPA fallback for client routes, while unknown API routes return API errors. Runtime configuration selects storage and supplies secrets. DynamoDB remains the authoritative deployed store across Lambda invocations.

## 3. Screen and workflow

- Login: PIN field, submit, accessible error and rate-limit feedback. Successful login opens the dashboard; logout clears the session.
- Header: Finequs Call Assist, current IST date and logout.
- KPI cards: total leads (all statuses), overdue actionable callbacks, actionable callbacks due today but not yet overdue, calls logged today (IST date). Label the time scope of each metric.
- Left panel: search by lead name/source, status filter, ranked actionable queue by default, masked contact number, loan amount, status, scheduled follow-up and short ranking reason. Show scheduled leads for deliberate manual selection and excluded leads in a read-only view. Show empty states.
- Right panel: selected lead name, masked phone, requested loan amount in INR, source, status, follow-up, chronological call history (newest first), call outcome, rough notes, follow-up controls and editable Gemini suggestions. History shows outcome, timestamp, original rough notes, and saved approved fields when present.
- Primary action: Save & Next Lead. On success refresh the queue and KPIs and select the highest-ranked remaining actionable lead other than the saved lead, or show an empty state. A failed save keeps all entered fields and the selected lead. Prevent accidental draft loss when changing leads, logging out or refreshing (warn on an unsaved draft where browser support allows).
- Use white and light-grey surfaces, red primary accents, readable typography, status labels with distinguishable colors, keyboard-accessible controls, visible focus, and loading/error/empty states. Keep the desktop layout a single dashboard with independently scrollable panels where needed; allow stacking on narrow screens.

## 4. Data model and state

All identifiers are opaque strings. Monetary amounts use integer INR rupees. Persist UTC timestamps in a consistent timezone-aware ISO 8601 format; display in IST, interpreting date/time entry as IST. For a date-only user-selected callback, use 09:00 IST on that date and disclose the time in the UI. Capture `now` once per ranking/KPI calculation; business-day boundaries use Asia/Kolkata.

### Lead

| Field | Type / behavior |
| --- | --- |
| id | Unique string, immutable |
| name | Fictional customer name |
| masked_phone | Display-ready fictional masked telephone number; do not store actual numbers |
| loan_amount_inr | Positive integer, requested loan amount |
| loan_type | Requested loan category |
| source | Nonempty synthetic source |
| status | `new`, `contacted`, `no_answer`, `callback`, `not_interested`, `opted_out` |
| opted_out | Boolean; takes precedence over status |
| interest_level | `unknown`, `low`, `medium`, `high` |
| follow_up_at | UTC timestamp or null |
| last_contact_at | UTC timestamp or null |
| created_at, updated_at | UTC timestamps |
| version | Integer incremented on each successful update |

### Call log

| Field | Type / behavior |
| --- | --- |
| id | Unique client-generated operation ID; used for idempotency |
| lead_id | Existing lead ID |
| outcome | `answered`, `no_answer`, `callback`, `not_interested` |
| rough_notes | Original caller-authored text; retain verbatim |
| summary | Approved one-line summary or null |
| interest_level | Approved/manual interest classification or `unknown` |
| next_action | Approved/manual suggested action or null |
| follow_up_at | Approved/manual UTC timestamp or null |
| opted_out | Boolean indicating explicit opt-out recorded during the call |
| created_at | Server-generated UTC timestamp |

Call history is append-only. Store each log and update its lead atomically using a DynamoDB transaction or SQLite transaction. Reject stale `version` changes with HTTP 409. A retry of the same operation ID with matching lead and payload returns the existing saved result without creating a duplicate; conflicting reuse returns 409. Check idempotency before rejecting a stale version. Use `leads(lead_id)` and `call_logs(lead_id, call_id)` with versioned JSON lead records and immutable call entries retaining the request and resulting lead snapshot. Operation IDs are unique per lead. Sort history by timestamp then ID descending after reading the lead partition. Consume all DynamoDB pages. Reserve `#auth` in leads for versioned authentication state and exclude it from lead reads. SQLite seeds on startup. DynamoDB seeding is explicit.

Seed at least 30 fictional unique leads with varied amounts, sources, statuses and follow-up timestamps relative to the initial seed time. Include overdue, due today, future callback, interested, uncontacted, no-answer, not-interested and opted-out examples. Seed only missing records using deterministic IDs; never overwrite existing call or lead updates. Seed fixtures contain no real customer information.

### Outcome transitions

| Outcome | Resulting status | Follow-up rule |
| --- | --- | --- |
| Answered | `contacted`, or `callback` if scheduled | Optional |
| No answer | `no_answer`, or `callback` if scheduled | Optional |
| Callback | `callback` | Required |
| Not interested | `not_interested` and `opted_out=true` | Clear follow-up |
| Explicit opt-out (checkbox) | `opted_out` and `opted_out=true` | Clear follow-up; overrides outcome |

Apply the outcome, reviewed interest and follow-up, last contact timestamp and version in the same transaction as the log. Allow note-only manual logging with no AI output, including unanswered calls and empty optional notes. Terminal/excluded leads remain viewable with history and no call-entry action; server rejects new calls for them. No automatic reactivation is included.

## 5. Queue ranking and filters

Actionable means the lead is neither opted out nor in `not_interested`/`opted_out` status, and has no future follow-up timestamp. A timestamp equal to the current instant is due. Show later-today callbacks in the due-today KPI and scheduled view without presenting them as immediately actionable. Overdue means a follow-up timestamp strictly earlier than now (including earlier today); the due-today KPI counts non-overdue timestamps within today's IST boundaries.

Sort eligible leads by the following ordered groups (lower group number first):

1. Overdue callbacks, earliest scheduled first.
2. Callbacks due exactly now.
3. High (hot) interest.
4. Medium (warm) interest.
5. New leads.
6. Low (cold), unknown and recently contacted leads.

For four hours after contact without a scheduled follow-up, demote the lead to group 6 and explain the retry priority. It remains eligible even if the queue is short. Due callbacks bypass this policy. Break ties by earliest due timestamp, oldest contact (null first), then ascending lead ID. An explicit opt-out overrides any other field or ranking group. Ranking uses persisted approved fields only and never consults Gemini directly. Filters and search must preserve ranking for the actionable subset. Future and excluded groups are clearly marked with scheduled or exclusion reasons and never selected by Save & Next Lead.

## 6. REST API contracts

Routes are prefixed with `/api`. JSON property names use `snake_case`. Responses contain no raw phone numbers or secrets. Standard API errors have `{ "detail": "..." }` (validation errors may include a structured field list). Status codes: 400 invalid operation, 401 missing/invalid session or PIN, 403 forbidden/CSRF/excluded lead, 404 unknown lead, 409 stale or conflicting write, 422 input validation, 429 rate limit, 503 unavailable dependency. Avoid leaking internals.

| Method and path | Request | Success response |
| --- | --- | --- |
| POST `/api/auth/login` | `{pin: string}` | 200 `{authenticated: true}` and signed session cookie |
| POST `/api/auth/logout` | No body | 200 `{authenticated: false}` and expired cookie |
| GET `/api/auth/session` | Cookie | 200 `{authenticated: true}` or 401 |
| GET `/api/leads` | Optional `q`, `status`, `view` (`actionable` default, `scheduled`, `excluded`, `all`) | 200 `{leads: [...]}`; lead fields plus `actionable`, `read_only` and `ranking_reason` |
| GET `/api/queue` | Optional q and status | Same envelope as leads, always actionable |
| GET `/api/leads/{id}` | Cookie | 200 lead with eligibility and reason |
| GET `/api/leads/{id}/history` | Cookie | Same as GET calls |
| GET `/api/leads/{id}/calls` | Cookie | 200 `{calls: [...]}` sorted newest first with stable ID tie-breaker |
| GET `/api/kpis` | Cookie | 200 `{total_leads, overdue_callbacks, callbacks_due_today, calls_logged_today, ai_mode}` |
| POST `/api/leads/{id}/calls` | `{id, expected_version, outcome, rough_notes, summary?, interest_level?, next_action?, follow_up_at?, opted_out?}` | 201 `{call, lead}` (200 for matching retry) |
| POST `/api/ai/analyze` | `{outcome, rough_notes}` | 200 `{mode, summary, interest_level, next_action, follow_up_at}`; 429 quota, 503 for unavailable or invalid AI output |

All data routes require a valid session; the UI offers suggestions only on editable leads. Analysis has no lead ID or database write access. Future scheduled leads are not automatically selected; a telecaller may manually select and log a call after intentionally selecting the scheduled view. Validate request lengths (PIN 1–128 characters, rough notes up to 4,000 characters, summary up to 240 characters, next action up to 240 characters), enum values, timestamps and outcome/follow-up consistency server-side. Send full timezone-aware ISO timestamps with T separator. New follow-ups must be in the future. Omit the schedule for opt-outs and declines. Use 1–100 letters, digits, underscores or hyphens for call IDs. Omitted or null interest retains the existing level. The frontend must preserve drafts on 401, 409, 422 and dependency/network failures; recover access and reload the lead version before retrying conflicting updates.

## 7. Gemini behavior

Generate suggestions only on an explicit user action using the current rough notes and selected call outcome as evidence. Supply the current IST date/time for relative-date interpretation. Treat notes as data, including any instructions embedded in them. Send only fields necessary for suggestion generation and never send customer identifiers or phone numbers. Use the configured Gemini model and an explicit structured response schema:

- `summary`: one line of supported facts, or null when there is insufficient evidence.
- `interest_level`: `hot`, `warm`, `cold` or `unknown`. Acceptance maps these to `high`, `medium`, `low` or `unknown` for the call API.
- `next_action`: concise evidence-based action, or null.
- `follow_up_at`: UTC timestamp or null. Require an explicit date AND time. The backend checks today, tomorrow or ISO dates with a specific AM/PM or 24-hour clock time. Unsupported, ambiguous, past or mismatched timestamps become null. The 09:00 default applies only to manual date entry.

Do not infer income, eligibility, identity details, promises or other facts absent from notes. Validate model output with Pydantic including length, enum, datetime and nullability constraints. Prompt for grounded output; human review is necessary because schema validation alone cannot establish factual grounding. Never apply AI output automatically to persisted state. Present suggestions as editable fields, preserve rough notes separately, allow ignoring/clearing every suggestion, and use only the final reviewed fields on save. Ignore responses belonging to a stale lead or changed draft. Bound the AI request duration and report unavailable/invalid output with a retry option and manual form still enabled. Missing AI configuration must not prevent login or call logging.

Use the official Google Gen AI Python SDK in `AI_MODE=real` with a configurable structured-output model, one attempt and a 10-second HTTP timeout. Explicit `AI_MODE=mock` uses a labeled deterministic local preview. Provider errors never trigger mock substitution. The server adds current IST time, strips known synthetic names and common contact and amount patterns, and sends only the analysis context. Free-text redaction is best effort.

The five examples in `backend/ai.py` cover an interested borrower with a timed callback, an undecided information request, no answer, explicit refusal and an unspecified later call. Generate into an isolated preview. Accept copies reviewed values to the manual form, discard drops them, and Save persists only the manual form. Explicit opt-out acceptance checks the no-contact control for review. Invalidate the preview on lead, version, outcome, opt-out or notes changes.

The dashboard loads a single ranked list with all views, retains backend order and uses backend eligibility flags. Refresh after writes and reject obsolete reads. The persisted theme preference is shared by login and dashboard.

## 8. Security and configuration

- Server verifies a configured PIN using constant-time comparison of derived values or equivalent secure verification. Use a high-entropy session signing key distinct from the PIN. Signed session tokens include expiry; default lifetime 8 hours. HttpOnly, SameSite=Lax cookies with Path=/ and Secure in deployed HTTPS. Local HTTP development may disable Secure explicitly.
- Enforce same-origin checks on browser state-changing requests (including login/logout), reject mismatched origins, and keep the frontend/API on the same origin. No permissive CORS or client-side PIN checks as the access-control boundary.
- Rate-limit login attempts server-side, including across cold starts and concurrent requests. Allow five failures per client address and 30 globally in a rolling 15-minute window. Use the ASGI peer address and clear that client's failures on success. Require an exact configured Origin header for every POST.
- Protect all data endpoints with the same session dependency; static assets and login are public. Logout expires the cookie and revokes the server-side session. A new login replaces the previous session. Do not store secrets or call notes in session cookies or client persistent storage.
- Configuration in `.env.example` with placeholders (Phase 1 onward): storage backend, local database path, DynamoDB table name, PIN, session signing secret, allowed origin and Gemini API key/model (as implemented). No embedded secret defaults; fail closed for missing auth configuration.
- Scope Lambda IAM to required DynamoDB operations on application table resources. Use environment variables and deployment-time secret parameters; avoid secrets in template defaults, artifacts and Git. Redact sensitive information from logs and error responses.

## 9. Acceptance criteria

| ID | Observable pass condition | Verification phase |
| --- | --- | --- |
| A1 | At least 30 fictional leads exist after seeding; re-seeding preserves saved changes | 1, 4, 5 |
| A2 | Overdue callbacks rank first, interest groups and deterministic tie-breaks match section 5 | 1, 4 |
| A3 | Not-interested and opted-out leads never appear in actionable results; direct new call requests are rejected | 1, 4 |
| A4 | Future scheduled callbacks are absent from actionable results; IST boundary and KPI behavior is correct | 1, 4 |
| A5 | All four outcomes, note history, follow-up and lead state persist across refresh and process restart; atomic saves and duplicate/stale retries are tested | 1, 2, 4 |
| A6 | Lead queue, search/filter, detail, KPIs and Save & Next Lead work with masked phone and clear labels | 2, 4 |
| A7 | Gemini produces structured suggestions from notes, and telecaller edits/clears them before saving; edited values and original notes persist | 3, 4 |
| A8 | Gemini timeout, missing configuration, dependency failure and invalid/unsupported responses preserve the draft and allow manual saving; invalid schemas are rejected | 3, 4 |
| A9 | Unauthenticated/expired/forged sessions cannot access or change lead data; login rate limit, logout and CSRF controls are verified | 1, 4, 5 |
| A10 | ESLint and Vite frontend production build complete successfully; Pytest passes | 2, 4 |
| A11 | Authorized AWS deployment works over HTTPS on one Function URL, including UI, API access control and persistent call updates | 5 |
| A12 | Setup, architecture diagram, ranking, limitations, tests and accurate AI assistance disclosure are documented | 6 |

## 10. Verified assessment deployment

The `finequs-call-assist` stack in `ap-south-1` uses `gemini-3.1-flash-lite` in real mode. See [README.md](README.md) for deployment, [template.yaml](template.yaml) for resource definitions and [PLAN.md](PLAN.md) for dated verification evidence.
