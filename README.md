# Finequs Call Assist

[Live demo](https://svzhzdt7dj4rhgwtic5cc5vcbm0yycve.lambda-url.ap-south-1.on.aws/) | [GitHub](https://github.com/neruban007/finequs-call-assist) | [Verification log](PLAN.md) | [API and specification](SPEC.md) | [Architecture PDF](docs/Finequs-Architecture.pdf)

A single-screen loan lead queue for one telecaller. Missed callbacks and scattered notes make it hard to decide who to call next. Call Assist puts overdue commitments first, explains each priority and keeps the last conversation beside the call form.

**All 32 leads and their histories are synthetic.** Use the privately supplied PIN and fictional notes only. The shared demo saves changes. A new login replaces the previous session. No calls are placed and no lending decisions are made.

## Try the workflow

1. Open **Lead queue**. Check the ranking reason, masked number, loan amount, source and previous interactions. Search or filter without changing priority order.
2. Compare **Upcoming** with **Excluded**. Future callbacks wait for their scheduled time. Declined and opted-out contacts are read-only.
3. Choose Answered, No answer, Call back or Not interested. Try the note *Interested in a personal loan. Requested a callback tomorrow at 10 AM.* A callback needs a future time.
4. Optionally select **Generate AI Suggestion**. Review, edit and accept the proposal or discard it. Original notes stay separate.
5. **Save & Next Lead** records the interaction, refreshes the queue and daily counts, and selects the highest-ranked remaining actionable lead. Reopen the lead to check its history.

## How priority works

[The ranking function](backend/domain.py) uses the same UTC instant for every row. It excludes opt-outs and declined leads first because a refusal must override any sales signal. The API also rejects new calls on these leads. Future follow-ups stay outside the immediate queue.

| Order | Eligible leads |
| --- | --- |
| 1 | Overdue callbacks, earliest due first |
| 2 | Callbacks due exactly now |
| 3-5 | High interest, then medium interest, then new leads |
| 6 | Remaining leads, including low or unknown interest |

An unscheduled contact in the last four hours moves to the last group to avoid immediate repeats. It stays eligible if the queue is short. Ties use due time, oldest contact (never contacted first), then lead ID. Loan size, identity and Gemini output never directly determine rank. Times are stored in UTC. Dates, callback entry and daily KPIs use IST. Due today excludes already overdue callbacks.

## Architecture

**[View the full architecture and data flow (PDF, 12 pages)](docs/Finequs-Architecture.pdf)** — engineering handover dated 22 December 2026, documenting the implementation at commit `8bf4b48`.

The document covers the AWS deployment topology, authentication and session lifecycle, lead ranking, dashboard data flow, Gemini integration, atomic saves and retries, DynamoDB data model, API contracts, operational boundaries and a worked callback example.

![The React dashboard connects to FastAPI on AWS Lambda over HTTPS. Lambda serves the frontend, stores leads and call logs in DynamoDB, sends optional analysis to Gemini and logs to CloudWatch.](docs/architecture.svg)

React, TypeScript, Tailwind CSS, shadcn/ui and Lucide keep the queue and editor on one screen. One HTTPS origin simplifies cookie and origin checks. FastAPI and Pydantic validate requests and suggestions. Mangum runs the same app in Lambda. Boto3 uses two on-demand DynamoDB tables for persistence across invocations. SQLite implements the same storage contract for offline development. AWS SAM defines the deployment in [template.yaml](template.yaml).

### From rough notes to saved history

![Telecallers can enter notes manually or review Gemini suggestions. AI failure preserves the notes. Saving checks eligibility and versions before updating the lead and history together. Conflicts preserve the draft.](docs/call-flow.svg)

- **AI boundaries.** The deployed model is `gemini-3.1-flash-lite`. The backend sends the outcome, minimized notes and current IST time. [The prompt](backend/ai.py) treats notes as data and forbids credit decisions. Pydantic checks a one-line summary, hot/warm/cold/unknown interest, next action and nullable follow-up. A date and specific time must be supported by the notes. Vague requests like *call later* leave the schedule empty.
- **Human control.** A valid schema cannot prove the summary is true. Analysis never writes to storage. A user must accept suggestions and save the call. The provider gets one attempt with a 10-second HTTP timeout. A failure leaves manual fields and notes available. Real mode never silently switches to mock.
- **Consistency.** [The API](backend/api.py) checks retries before version conflicts. Repeating the same operation ID and payload for a lead returns the original result. Conflicting reuse or a stale version returns 409. [Storage](backend/storage.py) pairs a versioned lead write with an immutable log in one SQLite transaction or DynamoDB TransactWriteItems request. A failed request keeps the in-memory draft. Refreshing the page can lose unsaved work.
- **Security.** [Server-side PIN verification](backend/auth.py) uses constant-time digest comparison. Signed sessions expire after eight hours. Deployed cookies are Secure, HttpOnly and SameSite=Lax. Every POST checks Origin against the Lambda event domain or the configured local origin. Data endpoints require authentication. The public URL serves the login screen. Persistent throttling limits failures to five per address and 30 globally per 15 minutes.

## Run locally on Windows

Use PowerShell, Python 3.12 x64 and Node.js with npm (tested with Node 26.15.1). From a parent directory, clone and install once. If already in the repository root, skip the first two commands.

```powershell
git clone https://github.com/neruban007/finequs-call-assist.git
Set-Location finequs-call-assist
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd --prefix frontend ci
```

**Terminal 1** starts FastAPI. Choose a local PIN. This path needs no AWS or Google account.

```powershell
$env:APP_ORIGIN = 'http://127.0.0.1:5173'
$env:APP_PIN = [System.Net.NetworkCredential]::new('', (Read-Host 'Local PIN' -AsSecureString)).Password
$env:SESSION_SECRET = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
$env:STORAGE = 'sqlite'
$env:AI_MODE = 'mock'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

**Terminal 2** starts the dashboard from the same root.

```powershell
npm.cmd --prefix frontend run dev
```

Open http://127.0.0.1:5173. Vite proxies `/api` to port 8000. SQLite seeds missing records on startup and keeps history across restarts. Generating a new signing secret expires previous sessions.

### Configuration

Use backend environment variables or copy [.env.example](.env.example) to an ignored `.env`. Never put secrets in Vite variables. The local commands explicitly choose a labeled mock preview. For real suggestions set these before starting Uvicorn in terminal 1.

```powershell
$env:AI_MODE = 'real'
$env:GEMINI_MODEL = 'gemini-3.1-flash-lite'
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Gemini key' -AsSecureString)).Password
```

| Variable | Value or purpose |
| --- | --- |
| `APP_PIN` | Private PIN. The deployment helper requires 6-128 digits. |
| `SESSION_SECRET` | Independently generated random secret, at least 32 characters |
| `APP_ORIGIN` | Exact local browser origin without trailing slash. Lambda derives its domain from the request event. |
| `STORAGE`, `SQLITE_PATH` | `sqlite` and `.local/finequs.sqlite3` locally. Lambda requires `dynamodb`. |
| `LEADS_TABLE`, `CALL_LOGS_TABLE` | Stack-provided DynamoDB table names |
| `AI_MODE`, `GEMINI_MODEL`, `GEMINI_API_KEY` | `mock` or `real`, selected model ID and private server key for real generation |

### Verification

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
$testDir = Join-Path .local ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=$testDir
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
node frontend/tests/workflow.cjs
```

Build includes TypeScript checking. The browser test needs Microsoft Edge and uses isolated SQLite data on port 18031. It exercises mock AI and real mode with a missing key. For a single-origin preview after building, set `APP_ORIGIN` to `http://127.0.0.1:8000` and restart Uvicorn. To test manual fallback locally, use real mode with `$env:GEMINI_API_KEY = ' '`, restart, generate a suggestion, then save manually.

## Requirements and evidence

| Evaluation area | Implementation and evidence | Boundary |
| --- | --- | --- |
| Reliability (35%) | 32 leads, four outcomes, callback validation, append-only history, duplicate protection and restart tests in [backend tests](backend/tests). Live DynamoDB persistence verified. | Unsaved drafts are memory-only. |
| Product judgement (25%) | Ranked reasons, search, filters, read-only exclusions, IST and Save & Next Lead. [Edge workflow](frontend/tests/workflow.cjs) and live smoke tests. | Single operator, no telephony. |
| Engineering and security (20%) | Versioned transactions, protected API, origin and session checks. [Lambda adapter tests](backend/tests/test_lambda.py) and seven live anonymous 401 responses. | Shared PIN and a global throttle can affect availability. |
| AI integration (10%) | [AI tests](backend/tests/test_ai.py) plus real generation, manual correction, persisted edits and failure fallback in Phase 5. | Free-text redaction and date interpretation are conservative. Never enter personal data. |
| Clarity and ownership (10%) | [Specification](SPEC.md), [test evidence](PLAN.md), diagrams, deployment and decisions here. | Assessment prototype. No production load or security certification. |

## AWS operations

The running `finequs-call-assist` stack is in `ap-south-1`. **Do not run first-create commands against the live stack.** For a fresh authorized deployment, use an existing private Mumbai bucket, AWS CLI profile `finequs-deployer`, AWS SAM CLI and the [scoped deployment policy template](deployment-policy.json) with account and bucket placeholders replaced. The helper creates named resources and requires the SAM transform permission.

```powershell
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe scripts/package_lambda.py
sam.cmd validate --lint --template-file template.yaml --region ap-south-1
sam.cmd build --template-file template.yaml --region ap-south-1
aws sts get-caller-identity --profile finequs-deployer --region ap-south-1
$bucket = Read-Host 'Existing private artifact bucket'
.\.venv\Scripts\python.exe -m scripts.deploy --bucket $bucket --mode real --model gemini-3.1-flash-lite
```

The packager selects Linux x86-64 Python 3.12 wheels and bundles the UI. The helper prompts privately, generates a session secret, uploads a SHA-256-addressed ZIP, creates the stack and seeds missing records. Use `--reuse-upload` only for an existing matching ZIP. Resume interrupted seeding with `.\.venv\Scripts\python.exe -m scripts.deploy --seed-only`.

For key rotation, use CloudFormation's previous template, change only `GeminiApiKey` and `GeminiModel` and retain other parameter values. Scope UpdateStack to the stack ARN and UpdateFunctionConfiguration to its Lambda. Restrict configuration access because privileged users can read Lambda environment variables despite CloudFormation NoEcho. The runtime role is scoped to the two tables and application logs.

**Costs and cleanup.** Lambda execution, DynamoDB requests and storage, CloudWatch logs (14-day retention), S3 artifacts, data transfer and Gemini usage can incur charges. After approval, an authorized administrator can delete the stack. Verify removal of the URL, Lambda, log group and role. Both tables are retained. Separately approve disposal of `finequs-call-assist-leads` and `finequs-call-assist-calls` and remove only the release ZIP and its versions from the application prefix. Preserve unrelated bucket contents. Revoke demo access and unused permissions.

## Ownership and next steps

The small dataset makes full lead reads and per-lead history reads for KPIs easy to verify. For production, measure query costs, index upcoming work, aggregate counters, add individual identities and audit trails, protect drafts, improve abuse controls and review data retention and provider consent.

ChatGPT and Codex assisted with planning, implementation, prompt design, testing, deployment and documentation. CodeRabbit reviewed a pre-infrastructure snapshot and identified a global login availability risk. [PLAN.md](PLAN.md) records the review scope, remaining findings and checks performed. The live app uses Gemini only for optional note analysis.
