# Finequs Call Assist — implementation plan

Each phase has a completion gate. Read `AGENTS.md` and `SPEC.md` before starting work, and update this file with observed results at the end of each authorized phase. Acceptance IDs refer to section 9 of `SPEC.md`.

## Phase 0 — Project harness and specification

- [x] Inspect repository and Git state (empty working directory except `.git`; initial branch `master`, no commits).
- [x] Define architecture, product scope, data model, API contracts, ranking and security decisions in `SPEC.md`.
- [x] Create `AGENTS.md`, `SPEC.md`, `PLAN.md`, `.gitignore`, and `README.md`.
- [x] Verify harness existence, ignore rules and agreement between documents.

Gate: five consistent harness files exist, with decisions and acceptance criteria documented. No application scaffold, dependency installation, credential requests or deployment. Await user authorization for Phase 1.

## Phase 1 — Backend, storage, authentication and queue

- [x] Scaffold Python 3.12/FastAPI services, Pydantic schemas and configuration with `.env.example`.
- [x] Implement matching SQLite and DynamoDB storage adapters, transaction semantics, version checks and operation idempotency.
- [x] Seed at least 30 synthetic leads idempotently, including all ranking/exclusion scenarios.
- [x] Implement PIN, signed expiring cookie, rate limiting, logout and same-origin protections.
- [x] Implement protected lead, history, KPI and call-log endpoints; deterministic ranking and outcome rules.
- [x] Test local restart persistence, seed behavior, auth, ranking, future dates, concurrent/stale saves and atomicity with Pytest.

Gate passed — local API works without AWS credentials; relevant A1–A5 and A9 backend checks pass.

## Phase 2 — Dashboard and manual call workflow

- [x] Scaffold React/Vite/TypeScript with Tailwind, shadcn/ui and Lucide React.
- [x] Implement PIN login, dashboard layout, IST date and KPI cards, searchable/filterable queue and selected lead details/history.
- [x] Implement call outcomes, original notes, follow-up date/time, explicit opt-out and Save & Next Lead.
- [x] Implement draft preservation, request loading/error states and read-only excluded view.
- [x] Integrate same-origin development proxy and backend production static asset serving.
- [x] Run ESLint, production build, Pytest and manual dashboard workflow checks.

Gate passed — complete manual workflow works without AI, including persistence after reload, A5/A6/A10.

## Phase 3 — Gemini integration

- [x] Implement server-side Gemini client and grounded structured prompt.
- [x] Validate output with Pydantic, use bounded timeouts and handle configuration/dependency failures.
- [x] Add explicit suggestion generation, editable results and manual override/discard; preserve original notes and protect against stale responses.
- [x] Add mocked tests for valid and malformed responses, failed requests, edits and manual save.
- [x] Run Pytest, ESLint, build and manual suggestion/fallback checks.

- [x] Fix initialization, draft comparisons, stale refreshes and post-save counts. Verify fresh browser workflows.
- [x] Add a shared light/dark toggle with persisted preference.

Gate passed locally for A5/A7/A8 with simulated provider responses. Live Gemini verification remains pending account access.

## Phase 4 — Accelerated release verification and AWS preparation

- [x] Recheck A1–A10 locally, using mock responses for Gemini and Moto for DynamoDB.
- [x] Review authentication, secrets, CSRF, cookie flags, route protection, validation, atomicity and request retries.
- [x] Verify backend, frontend, browser workflows, SAM configuration, Linux ZIP and repository hygiene.
- [x] Run CodeRabbit CLI on the application snapshot using an isolated temporary Git baseline.

Gate passed locally. A11 requires approved live deployment.

## Phase 5 — AWS SAM and live smoke test

- [x] Create SAM template and packaging for Python 3.12 Lambda/Mangum, DynamoDB, Function URL and React build.
- [x] Scope DynamoDB IAM permissions; configure parameters/secrets and HTTPS cookie settings.
- [x] Validate and build SAM locally in accelerated Phase 4.
- [ ] Obtain separate authorization for AWS resources/deployment and use authorized credentials only when needed.
- [ ] Deploy, seed safely, and test live HTTPS login, unauthorized requests, queue, manual save, restart/invocation persistence and configured AI success/fallback.
- [ ] Record endpoint, deployment/configuration steps and actual smoke-test results without exposing secrets.

Gate: A11 verified on live HTTPS. If deployment is blocked, record outstanding checks and the specific blocker.

## Phase 6 — Documentation and submission

- [ ] Complete README with setup commands, environment variables, seed instructions, local and cloud operation, testing and deployment.
- [ ] Add architecture diagram, deterministic ranking explanation, known limitations and accurate assistance disclosure.
- [ ] Verify links, instructions, clean repository contents, test evidence and submission requirements.

Gate: A12 verified and all remaining acceptance items accounted for.

## Verification log

| Phase | Check | Result |
| --- | --- | --- |
| 0 | `Get-ChildItem -Force` | Passed — only `.git` existed before edits |
| 0 | `git status --short --branch` | Passed — no commits yet on `master`, no existing changes |
| 0 | `git rev-parse --show-toplevel` | Passed — correct repository root |
| 0 | `Get-Item -Force AGENTS.md,SPEC.md,PLAN.md,.gitignore,README.md` | Passed — all five files present and nonempty |
| 0 | `git check-ignore --verbose --no-index` with representative secret, dependency, build, database and SAM paths | Passed — all sample paths ignored |
| 0 | `git check-ignore --quiet --no-index .env.example` | Passed — exit 1 from Git confirms example configuration remains trackable |
| 0 | Cross-document review and `git status --short --branch` | Passed — scope, stack, phase gates and acceptance criteria aligned; only five harness files untracked |
| 1 | Python 3.12.10, `python -m venv .venv`, pip install and `pip check` | Environment created, pinned dependencies installed, no broken requirements |
| 1 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.pytest-phase1-6915` | 17 passed, 0 failed, 1 Starlette HTTPX deprecation warning in 13.23 s |
| 1 | Uvicorn localhost restart test in suite | Two separate processes, unauthorized queue rejected, login/session, 32 leads, queue, save, logout, restart, detail and history verified |
| 1 | SQLite and Moto DynamoDB | Seed, ranking, idempotent retry, stale write, transactional rollback, persistent throttling and reopened storage passed |
| 1 | `coderabbit auth status` | Saved credentials unavailable inside sandbox. Optional review deferred |
| 2 | `npm.cmd --prefix frontend ci`, `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint`, `npm.cmd --prefix frontend run build` | All exited 0. Vite built 2,241 modules |
| 2 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.local/phase2-2041` | 17 passed, 0 failed, 1 Starlette HTTPX deprecation warning, 16.42 s |
| 2 | Local Playwright harness with Edge 159 through Vite and FastAPI production build | Both passed. Invalid/valid PIN, 32 leads, overdue, search and filters, unsaved switch guard, network failure and lost-response retry, session recovery after clearing cookies, all outcomes, Save & Next Lead, reload history, excluded leads and logout |
| 2 | Edge layout inspection | Screenshots reviewed at 1440 and 390 px. Checked horizontal overflow at 1440, 1024, 768, 390 and 320 px. No overflow detected |

## Phase 3 verification

| Command or check | Observed result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short --basetemp=.local/p3-9815` | 36 passed, 0 failed in 30.61 s. Default Windows pytest temp directory denied access, so a fresh project-local directory was used. |
| `python -m pip check` in the project venv | No broken requirements |
| `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint`, `npm.cmd --prefix frontend run build` | All exited 0. Vite built 2,242 modules. |
| `node frontend/tests/workflow.cjs` and `node frontend/tests/workflow.cjs --dev` | Both passed with Edge using isolated SQLite, local mock and missing-key real mode. Fresh PIN login, interrupted first list load, selection, restored/dirty drafts, stale suggestion rejection, correction, discard, manual fallback, persisted history, immediate counts, Save & Next, theme and widths 390/1366 verified. |
| Google Gen AI SDK | Tested schema request construction and parsing with a stubbed transport, plus mocked generation, quota, timeout, network, invalid model and malformed output tests. No live request. |

The UI verifies the login cookie before loading, ignores obsolete session errors, uses one ranked list snapshot and retries an interrupted initial load once. Form values are compared to their initial state. A confirmed save triggers an explicit data and timeline refresh. KPI tests cover the IST midnight boundary. The reported intermittent behavior was addressed through these paths without isolating a single original cause.

## Phase 4 verification

| Check | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=.local/release-8943 --tb=short` | 37 passed in 26.28 s including an added Mangum Function URL test. `pip check` passed. |
| `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint`, `npm.cmd --prefix frontend run build` | Exit 0 for each. Vite built 2,242 modules. |
| `node frontend/tests/workflow.cjs` and `node frontend/tests/workflow.cjs --dev` | Edge passed both runs with mock AI and missing-key fallback. Fresh login, failed initial fetch recovery, human correction, saved history and counts verified. |
| Ranking, opt-outs and persistence | Pytest covered overdue and future callbacks, exclusions, duplicate and competing saves, rollback, SQLite restart and mocked DynamoDB transactions. |
| `python scripts/package_lambda.py` in the venv | Windows binary-wheel fallback passed. Docker CLI unavailable. 4,901 files, 30,714,145 bytes zipped, 65,514,089 bytes expanded. Six ELF x86-64 extensions. Backend modules and built assets matched source byte for byte. |
| `sam.cmd validate --lint --template-file template.yaml --region ap-south-1` and `sam.cmd build --template-file template.yaml --region ap-south-1` | Both passed with SAM 1.175.0. SkipBuild references the verified ZIP. |
| Deployment helper | Offline mocked S3 and CloudFormation calls passed Botocore CreateStack parameter validation. Checked secrets separately from the template body. No AWS mutations. |
| Git hygiene | `git diff --cached --check` passed. Checked 38 indexed paths for generated artifacts and common credential patterns. |
| CodeRabbit | `coderabbit review --uncommitted --agent` completed on an isolated pre-infrastructure application snapshot because the project had no HEAD. One major, seven minor, six unverified observations. Reviewed locally with `coderabbit review findings`. |

CodeRabbit flagged a global login availability risk. The specified 30-failure rolling cap can temporarily block correct logins across clients. Existing sessions continue working. Preserve the agreed cap pending an approved change to abuse controls. Minor follow-ups cover AI timing restrictions interpreted as opt-outs, numeric date redaction, mobile header height, two test assertions and browser channel/readiness portability. The review raised no critical finding. The six unverified observations require separate triage. Infrastructure was checked independently with SAM lint, packaging checks and offline deployment validation.

The security review found a deployment blocker. The generated URL cannot be known when creating its own Lambda function. Lambda now validates POST Origin against the AWS event domain and forces Secure cookies. The regression test covers a mismatched Origin despite a matching spoofed Host, secure login, anonymous rejection and authenticated access. Local exact-origin checks remain in place. Verified server-side PIN comparison, persistent throttling, session revocation, protected routes, sanitized validation responses and conditional transaction writes.

## Local startup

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

## Known issues and open decisions

- Fixed stale form versions after callback saves. Retried lost responses using the original operation ID. Unconfirmed saves lock editing until resolved or discarded.
- Browser checks used an isolated local Playwright installation and disposable SQLite databases. The browser test simulated session loss by clearing cookies. Pytest verified expiry. Other browsers and physical devices remain unverified.
- Drafts are memory-only. Live Gemini access is unverified because no key was available. Free-text redaction and time parsing are conservative. See README for model configuration, review and failure reproduction.

- Initial ranking test exposed duplicate metadata when re-ranking. Fixed and reran the suite. Windows sandbox restricted asyncio loopback and temporary directory access. Final run used authorized local networking and an isolated pytest directory. Use a fresh empty directory for any custom pytest base path.
- KPI and retry reads target a small dataset. DynamoDB transaction behavior was exercised with Moto. Live IAM, Lambda source address forwarding, HTTPS and cloud persistence await Phase 5.
- Profile finequs-deployer and region ap-south-1 selected. Live permissions, Linux execution and HTTPS remain unverified. A private existing artifact bucket is required.

## Next step

Await human approval for Phase 5 AWS deployment, seeding and live HTTPS checks.
