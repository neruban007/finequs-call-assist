# Finequs Call Assist â€” implementation plan

Each phase has a completion gate. Read `AGENTS.md` and `SPEC.md` before starting work, and update this file with observed results at the end of each authorized phase. Acceptance IDs refer to section 9 of `SPEC.md`.

## Phase 0 â€” Project harness and specification

- [x] Inspect repository and Git state (empty working directory except `.git`; initial branch `master`, no commits).
- [x] Define architecture, product scope, data model, API contracts, ranking and security decisions in `SPEC.md`.
- [x] Create `AGENTS.md`, `SPEC.md`, `PLAN.md`, `.gitignore`, and `README.md`.
- [x] Verify harness existence, ignore rules and agreement between documents.

Gate: five consistent harness files exist, with decisions and acceptance criteria documented. No application scaffold, dependency installation, credential requests or deployment. Await user authorization for Phase 1.

## Phase 1 â€” Backend, storage, authentication and queue

- [x] Scaffold Python 3.12/FastAPI services, Pydantic schemas and configuration with `.env.example`.
- [x] Implement matching SQLite and DynamoDB storage adapters, transaction semantics, version checks and operation idempotency.
- [x] Seed at least 30 synthetic leads idempotently, including all ranking/exclusion scenarios.
- [x] Implement PIN, signed expiring cookie, rate limiting, logout and same-origin protections.
- [x] Implement protected lead, history, KPI and call-log endpoints; deterministic ranking and outcome rules.
- [x] Test local restart persistence, seed behavior, auth, ranking, future dates, concurrent/stale saves and atomicity with Pytest.

Gate passed â€” local API works without AWS credentials; relevant A1â€“A5 and A9 backend checks pass.

## Phase 2 â€” Dashboard and manual call workflow

- [x] Scaffold React/Vite/TypeScript with Tailwind, shadcn/ui and Lucide React.
- [x] Implement PIN login, dashboard layout, IST date and KPI cards, searchable/filterable queue and selected lead details/history.
- [x] Implement call outcomes, original notes, follow-up date/time, explicit opt-out and Save & Next Lead.
- [x] Implement draft preservation, request loading/error states and read-only excluded view.
- [x] Integrate same-origin development proxy and backend production static asset serving.
- [x] Run ESLint, production build, Pytest and manual dashboard workflow checks.

Gate passed â€” complete manual workflow works without AI, including persistence after reload, A5/A6/A10.

## Phase 3 â€” Gemini integration

- [x] Implement server-side Gemini client and grounded structured prompt.
- [x] Validate output with Pydantic, use bounded timeouts and handle configuration/dependency failures.
- [x] Add explicit suggestion generation, editable results and manual override/discard; preserve original notes and protect against stale responses.
- [x] Add mocked tests for valid and malformed responses, failed requests, edits and manual save.
- [x] Run Pytest, ESLint, build and manual suggestion/fallback checks.

- [x] Fix initialization, draft comparisons, stale refreshes and post-save counts. Verify fresh browser workflows.
- [x] Add a shared light/dark toggle with persisted preference.

Gate passed locally for A5/A7/A8 with simulated provider responses. Live Gemini verification followed in Phase 5.

## Phase 4 â€” Accelerated release verification and AWS preparation

- [x] Recheck A1â€“A10 locally, using mock responses for Gemini and Moto for DynamoDB.
- [x] Review authentication, secrets, CSRF, cookie flags, route protection, validation, atomicity and request retries.
- [x] Verify backend, frontend, browser workflows, SAM configuration, Linux ZIP and repository hygiene.
- [x] Run CodeRabbit CLI on the application snapshot using an isolated temporary Git baseline.

Gate passed locally. A11 requires approved live deployment.

## Phase 5 â€” AWS SAM and live smoke test

Preflight on 22 December 2026 verified the IAM user `finequs-deployer` in account `900212060407` and the absence of the stack in `ap-south-1`. The production build, SAM lint and SAM build passed. Reused the verified ZIP after CRC checks, matching all 18 backend and frontend files and inspecting six Linux x86-64 extensions. Pytest passed 37 tests in 22.27 seconds.

After approval the scoped PutObject succeeded with AES256 encryption. HeadObject verified the SHA-256 checksum and 30,714,145-byte length. The CLI login profile required local awscrt 0.38.3 for Boto3. Verified the deployer identity and checksum using Boto3 before running the interactive helper with --reuse-upload.

The first stack attempt reached ROLLBACK_COMPLETE. The operator identified missing cloudformation:CreateChangeSet on the SAM transform and reported the FinequsSamTransformAccess policy. On resume, STS confirmed the expected user and Boto3 matched the existing S3 checksum. The deployer lacked DeleteStack. The administrator initiated deletion and the waiter confirmed DELETE_COMPLETE for the stack ending 02ffe76e4795.

At 13:48 IST the real-mode helper reused the ZIP. The replacement stack ending 06fff387d291 reached ROLLBACK_COMPLETE. Post-rollback checks found neither table, Lambda, runtime role nor log group.

At 13:56 IST, DescribeStackEvents confirmed the previous denial of cloudformation:CreateChangeSet on the SAM transform. The administrator cleared the replacement stack after the deployer was denied DeleteStack. Verified DELETE_COMPLETE, then ran scripts.deploy with --reuse-upload --mode real --model gemini-3.6-flash. The SAM transform succeeded. Stack ending 02fff2d8b007 reached CREATE_COMPLETE without a rebuild.

[Live demo](https://svzhzdt7dj4rhgwtic5cc5vcbm0yycve.lambda-url.ap-south-1.on.aws/) in ap-south-1. Verified active Python 3.12 Lambda, DynamoDB configuration and both ACTIVE tables, restricted StoreAndLog role, URL permissions and log group with 14-day retention. HTTPS HTML, JS and CSS returned 200. Anonymous session, queue, leads, KPIs, history, AI and call-write requests returned 401.

Edge passed fresh PIN login, Secure HttpOnly SameSite=Lax cookie, 32 leads, 21 actionable, six overdue first, opt-out exclusion, Save & Next Lead after AI failure, count increment, notes and call history after reload and logout. A consistent DynamoDB scan independently confirmed 32 leads and L008 at version 1. One synthetic answered call remains. Two live AI attempts returned HTTP 503. Two private Google SDK model-list checks returned 401 UNAUTHENTICATED. Live generation and editing required a subsequent configuration update. Real mode retained.

Gemini rotation preflight on 22 December: private PowerShell input, Google ListModels 200, eight Flash models listed. Generation attempts on 3.6, 3.8, 3.7 and 3.5 Flash returned 503/504. 2.5 Flash Lite returned 404. Real 3.1 Flash Lite generation passed the application schema with a summary, warm interest, next action and null follow-up. CloudFormation UpdateStack returned AccessDenied. Confirmed CREATE_COMPLETE, original URL, original code hash and original 3.6 Flash configuration. No rebuild, replacement, reseeding or new infrastructure. The operator subsequently attached FinequsConfigurationUpdate.

At 14:24 IST, Google ListModels and structured generation passed again for `gemini-3.1-flash-lite`. CloudFormation UpdateStack reused the existing template and previous AppPin, SessionSecret and AiMode values. Events showed only App updated and the stack reached UPDATE_COMPLETE. Lambda remained Active in real mode with the same code SHA-256, role, DynamoDB backend and HTTPS URL. No rebuild or new resources.

Post-update checks passed. HTTPS HTML and assets returned 200 and the same seven unauthenticated probes returned 401. Live Edge verification passed PIN login and cookie flags, 32 leads, 21 actionable, six overdue first, opt-out exclusion and a real HTTP 200 suggestion with summary, warm interest, next action and null follow-up. Edited and accepted the summary, interrupted the next AI request in the browser, then saved L019 with Save & Next Lead. Verified the next selection, KPI increment, original notes and edited summary in history after reload, logout and 401 after logout. Consistent DynamoDB scan confirmed 32 leads and versions of 1 on both L008 and L019.

Cleanup after approval follows README. Delete only the application stack, separately handle both retained tables and the release object, and preserve the shared bucket.

- [x] Create SAM template and packaging for Python 3.12 Lambda/Mangum, DynamoDB, Function URL and React build.
- [x] Scope DynamoDB IAM permissions; configure parameters/secrets and HTTPS cookie settings.
- [x] Validate and build SAM locally in accelerated Phase 4.
- [x] Obtain separate authorization for AWS resources/deployment and use authorized credentials only when needed.
- [x] Deploy, seed and verify the live manual workflow and AI failure handling.
- [x] Verify real Gemini generation, editing, manual fallback and persistence through the deployed app.
- [x] Record endpoint, deployment/configuration steps and actual smoke-test results without exposing secrets.

Phase 5 gate passed for live HTTPS (A11), reviewed suggestions (A7) and manual fallback (A8). Phase 6 approved.

## Phase 6 - Documentation and submission

- [x] Document the live workflow, local setup, environment, seeding, AWS operations, cleanup and failure handling.
- [x] Add architecture and dataflow diagrams, ranking rationale, evaluation traceability, trade-offs and assistance disclosure.
- [x] Prepare a private submission email, walkthrough and checklist outside Git. No email sent.
- [x] Publish [main](https://github.com/neruban007/finequs-call-assist/tree/main) with the original history intact. Verified the remote default branch and release commit `3df2ae5`, public repository access and a byte-for-byte README match. Checked 20 internal document links.

Phase 6 gate passed for A12. The live and local checks below cover A1-A11 together with the preceding phase evidence. Video recording and submission are applicant actions.

### Final checks on 22 December 2026

| Check | Evidence |
| --- | --- |
| Backend | `python -m pytest -q -p no:cacheprovider --basetemp=.local/phase6-1428 --tb=short` using the project venv passed 37 tests in 28.36 s. pip check and an offline requirements dry run passed. |
| Frontend | `npm.cmd --prefix frontend run lint` and `npm.cmd --prefix frontend run build` passed, including TypeScript and 2,242 modules. The manifest matched the lockfile and an isolated npm ci plus build passed. |
| Local Edge | `node frontend/tests/workflow.cjs` passed mock and missing-key workflows using disposable SQLite. |
| Live HTTPS | HTML, CSS and JavaScript returned 200. Seven unauthenticated API checks returned 401. Edge passed PIN login, secure cookie flags, 32 leads, 21 actionable, six overdue first, exclusion checks and logout. |
| Live Gemini | Real analysis returned 200 for a synthetic timed callback. The preview showed high interest and a follow-up. Editing and acceptance passed without saving a call. Phase 5 covers persistence and manual recovery. |
| Repository | Reviewed ignore coverage, tracked paths, Git history, manifests and dependency checks. The credential-pattern scan flagged the deliberately invalid login in the rate-limit test. No actual credential or generated artifact was identified. Pattern checks cannot guarantee absence of secrets. |
| Scope | Updated the example model and first-create IAM policy template to reflect the verified deployment. No application changes, new live calls, redeployment or AWS policy changes during Phase 6. |

## Verification log

| Phase | Check | Result |
| --- | --- | --- |
| 0 | `Get-ChildItem -Force` | Passed â€” only `.git` existed before edits |
| 0 | `git status --short --branch` | Passed â€” no commits yet on `master`, no existing changes |
| 0 | `git rev-parse --show-toplevel` | Passed â€” correct repository root |
| 0 | `Get-Item -Force AGENTS.md,SPEC.md,PLAN.md,.gitignore,README.md` | Passed â€” all five files present and nonempty |
| 0 | `git check-ignore --verbose --no-index` with representative secret, dependency, build, database and SAM paths | Passed â€” all sample paths ignored |
| 0 | `git check-ignore --quiet --no-index .env.example` | Passed â€” exit 1 from Git confirms example configuration remains trackable |
| 0 | Cross-document review and `git status --short --branch` | Passed â€” scope, stack, phase gates and acceptance criteria aligned; only five harness files untracked |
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
- Drafts are memory-only. Live generation passed with the replacement key. Provider availability and quota can still affect suggestions. Free-text redaction and time parsing are conservative. See README for model configuration, review and failure reproduction.

- Initial ranking test exposed duplicate metadata when re-ranking. Fixed and reran the suite. Windows sandbox restricted asyncio loopback and temporary directory access. Final run used authorized local networking and an isolated pytest directory. Use a fresh empty directory for any custom pytest base path.
- KPI and retry reads target a small dataset. DynamoDB transaction behavior was exercised with Moto. Live source address forwarding was not independently inspected.
- The scoped deployer cannot delete stacks. Use an authorized operator for cleanup.

## Handover

The evaluator can use the README and the acceptance matrix in SPEC.md. The applicant must supply the PIN privately, record and link the walkthrough, confirm recipient access and send the submission before the deadline. Cleanup waits until evaluation is complete.
