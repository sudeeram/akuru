# Premier rollout, Operator support and AI Coins

Status — Ongoing · started 2026-11-27

See [local implementation and rollout instructions](../../backend/docs/student-ai-coins.md).

## Step 1 — Define access and rollout rules

- [x] Add Student and Premier Student categories, defaulting existing and new learners to Student. Give Admins control of Premier membership.
- [ ] Add feature audiences of Off, Premier only and All students. Preserve existing stable feature access during migration. Enforce each audience in the API and reflect it in navigation.
- [x] Keep enrolment, topic coverage, Tutor releases, formal-assessment restrictions and applicable usage limits in effect for both categories.
- [x] Document how Admins move a feature through repeated Premier feedback cycles, promote it to all students, or pause it. Feedback collection remains manual.

## Step 2 — Add the Operator role and support portal

- [ ] Give Operators a support portal for creating and updating Parent and Student accounts and issuing temporary password resets. Reuse the existing reset, session revocation and audit rules.
- [x] Reserve account deletion, staff-account management, Premier membership and feature rollout for Admins. Enforce these permissions on the backend, including direct URL and API access.
- [x] Restrict Operator access to the account and balance information required for support. Keep textbooks, assessments, Tutor conversations and other academic tools outside the Operator portal.
- [x] Verify Operators can see Parent and Student accounts in a read-only directory and all allocation quantities and assigners. Keep other staff members’ allocation prices and Admin cost reports out of the Operator view.

## Step 3 — Build the AI Coin wallet and assignment ledger

- [x] Give each student one shared balance across subjects and metered student AI features. Record allocations, debits, reversals and expiry as auditable ledger entries.
- [x] Let Admins and Operators assign coins with a required financial amount and currency, defaulting to LKR. Preserve the value entered for each assignment and record the assigning staff member and timestamp. Allow different prices for the same coin quantity. Exchange conversion is handled outside AKURU.
- [x] On every top-up, carry forward unexpired coins, add the new allocation, and set the wallet expiry to one year from that top-up. Save the post-top-up balance as the new 100% baseline for the donut. An expired balance contributes zero to the new baseline.
- [x] Expire unused coins with an audit record. Prevent automatic renewals. Block new metered AI work when coins are exhausted or expired, while keeping existing chats, textbooks and non-metered features available. Apply these rules to Premier Students as well.
- [ ] Use transactional, idempotent operations and test concurrent top-ups and requests, retries, expiry boundaries and refunds. Ensure concurrency cannot produce a negative spendable balance or duplicate a charge.

## Step 4 — Meter AI features and reconcile provider costs

- [ ] Inventory student AI operations and existing provider usage records. Define provisional, versioned coin rates for text, voice and other metered usage. Keep rates independent of allocation prices and document rounding and the treatment of failed requests.
- [x] Reserve coins before metered work and settle against actual usage when it returns. Release unused reservations safely. Keep existing technical quotas in force during the initial rollout and review them against measured results before deciding whether to retire them.
- [ ] Link each student action and ledger entry to all attributable provider calls, including checks, retries and fallbacks. Record the feature, provider model, measured units, applicable USD rate version, estimated cost and reconciliation state. Count each provider call once.
- [ ] Track failed or uncharged work that still incurred provider cost. Flag missing usage or rate data as unknown. Record Admin, evaluation and platform usage separately from student charges. Support comparison with provider billing totals where available.
- [ ] Preserve historical estimates when rates change. Report USD per 100 coins spent as attributable USD cost divided by coins spent, multiplied by 100. Show uncharged spend separately and display no ratio when the denominator is zero.

## Step 5 — Build the student and staff views

- [ ] Add a top-bar donut with grey for spent and green for available. Switch available to amber below 20% and red below 10%. Show the percentage, coin balance and actual token usage on hover, keyboard focus and tap. Display an explicit zero or expired state and include readable labels alongside colour.
- [x] Show balance, expiry and utilisation by feature from Admin Accounts. Keep allocation amounts in currency and provider costs out of Student and Parent views.
- [x] Add a dedicated AI Coins item in the Admin navigation with filterable allocation history. Show student, coins assigned, value, currency, assigning staff member and timestamp. Give Operators a shared allocation history.
- [ ] Add an Admin-only cost and usage report filtered by student, feature, model and period. Show allocated, spent and expired-unused coins, actual measured provider usage, estimated USD spend, uncharged spend and USD per 100 coins spent. Make missing estimates identifiable.
- [ ] Use the measured relationship to review provisional rates. Platform and staffing costs and commercial price models can be added in a later phase.

## Step 6 — Verify and roll out

- [ ] Choose and document the opening-balance policy before enforcing coin deductions for existing users. Test API role boundaries, reporting visibility and migration of existing accounts.
- [ ] Test a full allocation and spend cycle, expiry and top-up, request denial, wallet reset, multi-call cost attribution and reconciliation. Verify accessibility and both student categories.
- [ ] Pilot the metering and reports, compare coin debits with provider usage, and review charges and discrepancies before wider release. Record acceptance and the feature switches used for rollout.

## Local acceptance and remaining rollout work

The local migration and schema check passed. The backend suite passed 697 tests with one skip, and the frontend passed all 123 tests, typecheck, lint and build. The Operator and Admin routes load from the local frontend, and anonymous access to staff, student and cost APIs returns 401. PostgreSQL integration tests cover role permissions, allocation visibility, duplicate top-ups, concurrent reservations, expiry, top-up after expiry and reconciling multiple invocations without counting their coins twice.

- [x] Verify the signed-in Admin cost and allocations view, Operator allocation history and Student wallet. The Student wallet opened from the keyboard and displayed the balance and token count.
- [ ] Check the full signed-in journey on a narrow mobile viewport.
- [ ] Reconcile a live, budgeted pilot against the provider statement. The current report shows identifiable router failures as unknown. Realtime billing and SDK-internal retries still lack complete cost attribution.
- [ ] Confirm opening balances and provisional rates before wider enforcement. No automatic conversion of the existing allowances is planned.
