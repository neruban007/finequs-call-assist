# Finequs Call Assist

A single-screen smart call queue for one telecaller managing fictional loan leads. Finequs Call Assist prioritizes due callbacks and interested leads, preserves call notes and history, and keeps opted-out and not-interested customers out of actionable queues.

The telecaller can record answered, no answer, callback and not interested outcomes, manually edit the summary, interest, next action and follow-up, and use **Save & Next Lead** to continue working through the queue.

## Project status

Phase 3 includes reviewable call suggestions, manual fallback, fresh-session recovery and a persisted light/dark preference. Live Gemini account access remains unverified.

## Technology and architecture

- React, Vite, TypeScript, Tailwind CSS, shadcn/ui and Lucide React.
- Python 3.12, FastAPI and Pydantic with separate domain and storage layers.
- DynamoDB via Boto3 in AWS and persistent SQLite for local development without AWS credentials.
- Google Gemini API for human-reviewed, optional structured suggestions.
- AWS SAM, Lambda, Mangum and a single HTTPS Lambda Function URL serving both the React build and API.
- Server-side PIN and signed session cookie, Pytest, ESLint, CodeRabbit CLI and Git.

The detailed architecture diagram and deployment topology will be added in Phase 6.

## Setup and local development

From the project root in Windows PowerShell, use Python 3.12 and Node.js with npm (verified on Node 26.15.1 and npm 11.21.3). Run once on a fresh checkout.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
```

From the repository root in Windows PowerShell, start FastAPI in terminal 1.

```powershell
$env:APP_ORIGIN = 'http://127.0.0.1:5173'
$env:STORAGE = 'sqlite'
$env:AI_MODE = 'mock'
$env:APP_PIN = [System.Net.NetworkCredential]::new('', (Read-Host 'Local PIN' -AsSecureString)).Password
$env:SESSION_SECRET = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

In terminal 2 from the same root, install locked dependencies on first use and start Vite.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open http://127.0.0.1:5173 and enter the PIN from terminal 1. Vite forwards relative API requests to port 8000 and preserves the configured Origin.

The generated signing secret expires existing sessions on restart. SQLite seeds 32 synthetic leads into `.local/finequs.sqlite3` and preserves saved interactions. Unsaved drafts stay in memory during reauthentication. Reloading or closing the tab discards them after any browser warning.

For a single-origin local production preview, run `npm.cmd --prefix frontend run build`, set `$env:APP_ORIGIN = 'http://127.0.0.1:8000'` in terminal 1 and restart Uvicorn with the same command. Open http://127.0.0.1:8000. FastAPI serves the built assets and API. The template `.env.example` defaults to this origin.

Every POST requires the configured Origin. Use the session cookie for protected routes. See [SPEC.md](SPEC.md) for payloads. DynamoDB mode requires pre-existing tables named by `LEADS_TABLE` and `CALL_LOGS_TABLE` and explicit seeding through `backend.seed.seed`. Deployment configuration follows in Phase 5.

## Gemini and local mock mode

The startup commands use explicit **mock** mode. It labels the preview, uses simple local rules and makes no Google requests. For real mode, first install the updated Python requirements, then set these variables in terminal 1 before starting or restarting Uvicorn. Use a structured-output model enabled for your account. The example uses [Gemini 3.6 Flash](https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash).

```powershell
$env:AI_MODE = 'real'
$env:GEMINI_MODEL = 'gemini-3.6-flash'
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Gemini API key' -AsSecureString)).Password
```

The backend defaults to real mode. A missing key leaves manual logging available. Keep credentials in backend environment variables or the ignored root `.env` file. Only the theme preference goes into browser local storage.

Select an outcome, enter fictional notes and click **Generate AI Suggestion**. Edit the preview, then accept to copy it into the call form or discard to keep your existing fields. Confirm any opt-out checkbox before saving. Saving ignores unaccepted suggestions and preserves original notes.

Authenticated `POST /api/ai/analyze` accepts `outcome` and `rough_notes`. The backend supplies current IST time, strips known fictional names and common contact/amount patterns and sends no lead record. Free-text redaction is best effort. The Google Gen AI SDK requests structured JSON and Pydantic validates the result. The response includes `mode`, nullable one-line `summary`, `interest_level`, nullable `next_action` and nullable UTC `follow_up_at`. Hot, warm and cold map to high, medium and low. Unknown stays unknown.

| Prompt example | Expected review |
| --- | --- |
| Interested in a personal loan, call tomorrow at 10 AM | Hot, callback at 10 AM IST tomorrow |
| Wants more information and is undecided | Warm, provide information, no date |
| No answer | Unknown, no invented intent |
| Declined and requested no further calls | Cold, do not contact, no date |
| Call later | Callback action with no time |

Automatic timing requires today, tomorrow or an ISO date plus a specific AM/PM or 24-hour time. Other schedules can be entered manually. The provider gets one attempt with a 10-second HTTP timeout. Missing credentials, invalid models, quota, transport and invalid output errors allow retry and manual saving. Real mode never switches to mock.

To reproduce failure locally, set `$env:AI_MODE = 'real'` and `$env:GEMINI_API_KEY = ' '` in terminal 1 and restart Uvicorn. The whitespace key is rejected locally even with a dotenv file. Generate with synthetic notes, verify the missing-key error, then save manually and check history. The browser test also exercises this path with an isolated database.

## Queue ranking

Due and overdue callbacks come first, followed by high and medium interest leads, new leads and remaining eligible leads. Unscheduled leads contacted within four hours rank last and remain eligible. Future callbacks, opted-out contacts and not-interested leads are excluded from the actionable queue. Stable timestamp and ID tie-breakers make ranking deterministic. See `SPEC.md` for exact rules and IST date handling.

## Testing and security

Run from the repository root.

```powershell
New-Item -ItemType Directory -Force .local | Out-Null
$testDir = Join-Path .local ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=$testDir
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
node frontend/tests/workflow.cjs
node frontend/tests/workflow.cjs --dev
```

Phase 4 passed 37 backend tests, TypeScript, ESLint and the production build. Both Edge workflows passed using Playwright Core with installed Microsoft Edge and disposable SQLite data on ports 18031/18032. They simulate a failed first lead fetch, test fresh login without a reload, verify clean and edited drafts, review and discard suggestions, exercise manual fallback and check call history and counts immediately after saves. The UI uses one ranked snapshot, verifies login, ignores stale responses and refreshes explicitly after a confirmed write. Live Google API access remains unverified. See [PLAN.md](PLAN.md) for results.

## Deployment

### Build locally on Windows

Use Python 3.12 x64, npm, and SAM CLI (tested with 1.175.0). Run in the repository root after the Python setup above.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe scripts/package_lambda.py
$env:SAM_CLI_TELEMETRY = '0'
sam.cmd validate --lint --template-file template.yaml --region ap-south-1
sam.cmd build --template-file template.yaml --region ap-south-1
```

Docker was unavailable. The packager installs pinned binary Linux x86-64 wheels targeting Python 3.12 on Amazon Linux 2023, checks ELF architecture, archive integrity and uncompressed size, then includes backend modules and the Vite build. SAM uses the prebuilt `.aws-sam/release.zip` via SkipBuild. Rebuild the ZIP after source changes. A local Windows virtual environment contains incompatible native modules. [AWS Python packaging guidance](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html)

### First deployment after approval

The stack name is `finequs-call-assist`. Use an existing private S3 artifact bucket in `ap-south-1` with standard S3 encryption. The helper selects `finequs-deployer` and `ap-south-1` explicitly. Confirm the account before deploying. The commands below upload the ZIP, submit the SAM template through CloudFormation, wait for creation and seed missing fictional leads. They require AWS authorization.

```powershell
aws sts get-caller-identity --profile finequs-deployer --region ap-south-1
$artifactBucket = Read-Host 'Private artifact bucket in ap-south-1'
.\.venv\Scripts\python.exe -m scripts.deploy --bucket $artifactBucket --mode mock
```

For real Gemini, replace the last command with `.\.venv\Scripts\python.exe -m scripts.deploy --bucket $artifactBucket --mode real --model gemini-3.6-flash`. Choose one mode before creation. The helper prompts privately for a 6–128 digit PIN and, in real mode, a Gemini key. It generates a random session secret. CloudFormation NoEcho parameters populate Lambda environment variables. Restrict access to function configuration because privileged readers can retrieve those values. Secrets stay out of Git, command arguments, output URLs and deployment files.

The helper creates a new stack only. If creation succeeded and seeding was interrupted, resume with `.\.venv\Scripts\python.exe -m scripts.deploy --seed-only`. DynamoDB tables are retained on stack deletion and replacement. Check for retained names before recreating a failed stack.

### Permissions and post-deployment checks

[deployment-policy.json](deployment-policy.json) is a scoped first-create and seeding policy for the deployment principal. Replace ACCOUNT_ID and BUCKET_NAME before use. It assumes the default stack name, no separate CloudFormation service role and no customer-managed KMS key. It covers stack creation and polling, object upload/read under the stack prefix, the named Lambda and URL permissions, the named role and Lambda-only PassRole, the two DynamoDB tables, and the log group with 14-day retention. Some read and cleanup actions support resource stabilization and rollback. Seed-only data permissions are Scan on leads and PutItem on both tables. Remove those grants after seeding if reseeding is unnecessary. The policy has not been verified against account boundaries or organization policies.

The runtime role only reads/writes the two application tables and writes log streams. DynamoDB transactions use underlying item permissions. The public URL serves login and static files. Both public invocation grants are URL-scoped. Application API access requires the signed cookie, and Lambda validates POST Origin against the platform-provided Function URL domain. [DynamoDB transaction permissions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html) · [Lambda URL permissions](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html)

After approval and deployment, open the printed HTTPS URL. Check anonymous queue rejection, login, 32 leads, overdue ranking, a saved manual call after reload, opt-out exclusion, AI mode and logout. Live AWS checks remain pending.

## Known limitations

KPI calculation reads all lead histories and is intended for this small dataset. One login replaces the previous session. AWS behavior remains unverified. The product scope is one telecaller and synthetic loan leads. Actual telephony, loan processing, signup, multi-user roles and additional analytics are outside scope.

## AI assistance disclosure

ChatGPT and Codex assisted with the harness, implementation, prompts, SDK integration, browser verification, tests, packaging, infrastructure and documentation. CodeRabbit reviewed the pre-infrastructure application snapshot. Its major finding concerned login availability. The global cap of 30 failures in 15 minutes can temporarily prevent valid logins across clients. Seven minor findings and six unverified observations are recorded in [PLAN.md](PLAN.md).

## Project documents

- [AGENTS.md](AGENTS.md) — permanent engineering and verification rules.
- [SPEC.md](SPEC.md) — product requirements, data model, APIs, ranking and acceptance criteria.
- [PLAN.md](PLAN.md) — phase checklist, verification evidence and outstanding decisions.
