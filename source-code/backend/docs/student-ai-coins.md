# Student rollout and AI Coins

## Account and feature controls

- In **Admin → Accounts & enrolments**, select a learner to review their balance and choose Student or Premier Student. This page also has the form for creating Operator accounts. Existing learners default to Student.
- In **Admin → AI Coins**, assign coins, review allocations and view estimated provider costs. Set each Tutor capability's audience to **Off**, **Premier only** or **All Students**. Gather feedback from Premier Students, repeat the pilot as needed, then select **All Students**. Course enrolment, coverage, release gates and formal-assessment restrictions still apply.
- An Operator signs in to **Account support** to create Parent and Student accounts, edit display names, reset passwords and assign coins. Resets revoke sessions and require a replacement password at next sign-in. Operators can see Parent and Student accounts in a read-only directory and all AI Coin allocations, including who assigned them. They can see the original amount and currency for their own assignments. Admins can see every allocation’s financial details and recorded USD value. Students see only their own coin balance and usage. Parents and Students do not see allocation prices or provider costs.

## Wallet behaviour

Adding coins records the quantity, currency, amount, assigning staff member and timestamp. LKR is the default. The amount can vary on each assignment. A top-up starts a new one-year expiry and sets the donut baseline to the post-top-up balance. The previous balance carries forward while it is valid. After expiry the spendable balance is zero, and the next wallet write records the expiry when applicable. Coins never renew automatically.

Text Tutor, Tutor assessment feedback, standard model-based assessment feedback and Tutor voice use the same wallet when enforcement is enabled. Deterministic scoring and access to saved content are free. Existing technical Tutor limits still apply. The text rate is 100 coins per 1,000 text tokens (1 coin per 10 tokens). Voice uses 1 coin per 60 seconds. Both rates round up per charged operation. Existing ledger entries and reservations retain the rate recorded when created. The system reserves an upper estimate before making a provider call. It releases an unused reservation on failure and records any usage above what can be settled against that reservation. Missing provider usage can limit reconciliation. Text Tutor currently uses the reserved estimate as its settlement fallback when the provider omits token totals.

## Cost report and rollout

`AKURU_AI_USD_RATES` takes a JSON object keyed by exact model ID with a pair of USD prices per million input and output tokens. Enter rates applicable to the accounts being measured. New supported invocations record the rates used and the estimated USD amount at completion. Historical invocations without prices or usage stay unknown. Known unattributed cost and unknown invocation estimates are shown separately. Failed account-router attempts linked to an invocation are reported as unknown. The ratio uses estimated USD and coins from matched operations, preventing unmatched spend or unpriced debits from distorting that sample. Report date filters use UTC and the end date is exclusive.

Start with `AKURU_STUDENT_COINS_ENFORCED=false`. The default opening balance is zero, with no silent conversion from legacy Tutor allowances. Before enabling enforcement, assign an opening balance to each learner who should retain metered access. Exercise one confirmed top-up and Tutor cycle using a local or pilot learner, and compare coin debits, token usage and the provider account's billing totals. Realtime voice does not currently expose complete billable provider usage to this report. Provider-side retries and separately billed tools may also appear only on the provider statement. Treat the USD report as an estimate.

The rollout remains local. Complete a narrow-screen browser check and a live provider billing reconciliation before enabling enforcement for students.

The Admin cost report shows the estimated USD per 100 coins for each student and for all students together. The overall figure divides the combined matched cost by the combined matched coin debits and multiplies by 100. The report shows how many coins contributed to the estimate. Usage without a recorded complete estimate stays outside the averages.
