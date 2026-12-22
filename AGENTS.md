# Finequs Call Assist — project instructions

## Workflow

- Read this file, `SPEC.md`, `PLAN.md` and `README.md` before implementing any phase. `SPEC.md` defines expected behavior and `PLAN.md` records progress and verification evidence.
- Preserve the approved architecture unless the user approves a change. Run relevant tests and builds, resolve failures before proceeding, and stop at the current phase gate with a summary for human review.
- Work incrementally in phase order. Obtain the user's approval before advancing beyond the currently authorized phase. Preserve working behavior across phases.
- Inspect Git status before editing. Keep changes focused, preserve existing user changes, and never commit secrets or real customer data.
- Update `PLAN.md` at each phase gate with completed tasks, commands and actual results, known issues, and next steps. Distinguish pending verification from successful checks.
- Resolve specification changes explicitly and update all affected harness documents. Report blockers and limitations accurately.

## Architecture and stack

- Frontend: React, Vite, TypeScript, Tailwind CSS, shadcn/ui, Lucide React. Build an original, accessible single-screen fintech dashboard.
- Backend: Python 3.12, FastAPI, Pydantic, Boto3. Separate HTTP routes, application/domain logic, and storage adapters.
- Deployment: AWS SAM, AWS Lambda, Mangum, Lambda Function URL. Serve the built frontend and REST API through the same HTTPS origin; no additional hosting service is required.
- DynamoDB is the deployed source of truth. Use a persistent SQLite local adapter with equivalent behavior so development needs no AWS credentials. Store local databases in an ignored directory. Use explicit, idempotent synthetic seeding and never reset existing lead history on startup.
- Atomically persist each call log and associated lead update. Use conditional/versioned writes and request identifiers to handle retries and concurrent updates. Follow the contracts in `SPEC.md`.
- Keep ranking deterministic and independent of Gemini. Use UTC for stored timestamps and IST (Asia/Kolkata) for business-day boundaries and presentation.
- Gemini is a server-side optional aid to manual logging. Validate structured output with Pydantic, enforce evidence-based suggestions, and require human review. AI failures must preserve the form and permit manual saving.

## Security and conventions

- Configure secrets through environment variables. Provide `.env.example` with placeholders and document required variables. Never expose secrets in the Vite bundle, source, logs, tests, or committed files.
- Use server-side PIN verification, signed expiring HttpOnly session cookies, persistent login rate limiting, and same-origin CSRF protections for state-changing authenticated requests. Production cookies must be Secure. Protect every lead, history, KPI, call and AI endpoint.
- Use scoped IAM permissions for the application's DynamoDB resources. Do not allow public data access merely because the Function URL accepts browser requests.
- Validate input and response shapes, normalize timestamps, and use consistent error responses. Avoid logging PINs, cookies, phone numbers, or free-text notes.
- Keep types explicit, business rules testable, and dependencies minimal. Prefer small modules with clear ownership and reuse existing logic. No unrelated features or proprietary interface copies.
- Use fictional data only. Mask phone numbers on the API and UI. Exclude opted-out and not-interested leads from actionable queues and reject new call logging against them at the server.

## Verification requirements

- Phase 1 onward: run applicable backend checks with Pytest, including persistence, queue ranking, authentication, authorization, and atomic save behavior.
- Phase 2 onward: run ESLint and the frontend production build. Manually exercise the main dashboard workflow and record any unverified browser behavior.
- Phase 3 onward: test AI success, invalid output, failure, user edits and manual fallback without requiring a live Gemini API for automated tests.
- Phase 4: run the complete test suite, review security and run CodeRabbit CLI. Record its actual findings and resolutions; report unavailability if blocked.
- Phase 5: validate/build SAM, obtain authorization before creating or deploying AWS resources, and verify the live HTTPS workflow and access controls when deployment is available.
- Phase 6: verify documentation, reproducible setup, architecture, ranking explanation, limitations, and accurate ChatGPT/Codex/CodeRabbit assistance disclosure.
- Never claim a command, test, review, or deployment succeeded without executing and observing the result. Do not request credentials, create paid resources, install dependencies, or scaffold application code in Phase 0.
