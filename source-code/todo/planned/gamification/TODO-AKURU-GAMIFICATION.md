# AKURU gamification and safe peer learning

Status — Planned
Prepared — 30 November 2026

## Objective

Help students build a study routine, return to challenging topics and recognise their own progress. Introduce peer interaction through shared learning goals and predictable safety controls. Use the existing iGCSE Biology Guided Tutor cohort for the first release because its question bank, attempts and XP are already available. Offer equivalent credit for accessible activity formats.

The local Duolingo analysis informed this plan. Its design examples are reference material. Its illustrative thresholds and reward mechanics are neither AKURU requirements nor claims about current Duolingo behaviour.

## What to bring into AKURU

| Mechanism from the analysis | AKURU decision |
| --- | --- |
| XP and immediate feedback | Preserve previously awarded XP in lifetime and daily totals. For new Guided Practice submissions, award 10 XP on a saved answer and 20 XP per indicative mark earned. For example, 3 of 5 marks earns 70 XP. Pending feedback updates the original award. No per-question XP cap beyond its available marks. In Practice, show what was earned and give the learner a clear way to continue learning. XP reflects participation and indicative performance. Course access, grades and mastery use their own rules. |
| Daily quests and streaks | Begin with one flexible weekly target. Count meaningful practice on distinct days. Rest days, missed weeks and catch-up carry no penalties. Add optional daily suggestions only if the weekly goal helps. |
| Perfect lessons and personal records | Later recognise first success, successful correction and delayed progress as distinct outcomes. Measure learning with fresh material and delayed review. Avoid encouraging easy questions, speed or perfect scores as the main objective. |
| Monthly quests and badges | Add optional curriculum-based challenges when several topics have enough published material. Keep earned recognition visible privately. Provide a similar solo path and an opportunity to try again later. |
| Friends Quests, Friend Streaks, gifts and nudges | Adapt into mutually accepted shared goals with flexible contributions. Use preset praise instead of transferable gifts. Give participation credit privately and automatically stop prompts when someone leaves. |
| Feed and learning path | Use Today for personal next actions and the existing Community for structured social interaction. Reuse published topics and enrolment for progression. Add shareable milestones only after the social pilot passes. |
| Leagues, XP boosts, Gems, chests, Energy and Hearts | Leave public rankings, demotion, multiplier timers, random rewards, purchasable advantages and penalties for wrong answers out of this roadmap. The AI Coins balance is a separate usage allowance. |

## Phase sequence

The learner counts are planning guides for **eligible active learners** who completed at least one relevant activity in the previous 28 days. For peer phases, count learners within approved cohorts where matching is feasible. Cohort readiness, student choice and moderator capacity determine release.

| Phase | Suggested scale | Deliverable and gate |
| --- | --- | --- |
| 0. Define and measure | Current pilot | Confirm existing Practice awards reconcile with Today, agree qualifying activity and reporting windows, and collect a short baseline. Confirm kill switches and who owns each later safety decision. |
| 1. Private Weekly Goal | 2–10 pilot learners | Add an opt-in Today card for a suggested three practice days per week. Show progress and a link into Practice, with a simple private celebration on completion. A learner can pause and restart. Ship and validate this on its own. |
| 2. Private progress milestones | 10–30 | Add a small set of achievements for breadth, steady practice and revisiting a challenging topic. Add completed Flashcards sessions only after validating their completion signal. Milestones about correcting a mistake depend on the separately planned Practice History and Retry work. |
| 3. Optional revision challenges | 25–60 | Offer a choice of topic-based goals, such as reviewing several topics over four weeks. Use published content, offer an equivalent shorter or more accessible path, and keep progress private. |
| 4. Safe peer foundations | 15–30 within approved cohorts | Add verified roster membership, cohort controls, separate participation consent, moderator tooling and an emergency pause. Exercise the full reporting and abuse-response workflow before opening invitations. |
| 5. Supervised Study Together pilot | 10–30 consenting learners in a ready cohort | Pilot one invite-only shared weekly goal. Two eligible learners accept independently and contribute their own practice. Show collective progress plus each learner's own private contribution. Include a comparable solo route and no peer ranking. |
| 6. Cohort challenges and optional celebrations | 50–150 active learners across ready cohorts | Try collective milestones using a safe minimum group size. Pilot preset praise only after invite and block controls are proven. Expand cohort by cohort, with optional and limited notifications. |
| 7. Review and selective expansion | 150+ with staffed moderation | Review delayed learning, return after breaks, student feedback and safety/equity outcomes. Extend mechanisms only after they show benefit. Consider private seasonal goals or additional study formats before adding any new social surface. |

## First build — private Weekly Goal

- [ ] Add a feature-flagged Today card with a private progress indicator, suggested three-day goal, clear completion state and a link to Guided Practice. Pilot with the existing Premier learners. Existing lifetime XP, daily XP and the current XP formula remain available.
- [ ] Count a server-confirmed Guided Practice answer submission on its eligible practice date. A day counts once. A retry can still earn normal XP. Opening a page, requesting a hint, revealing an answer or missing a day has no effect on the goal.
- [ ] Use Monday–Sunday in a defined timezone, starting with Asia/Colombo for the pilot. Have a single source of truth for date boundaries. No speed, accuracy or AI score threshold for the participation goal. Confirm that available qualifying activity is equitable for students with different AI Coin balances before wider release.
- [ ] Show an accessible progress label and a brief text confirmation. Support keyboard navigation and reduced motion. Keep the card private and avoid peer prompts or notifications in this release.
- [ ] Test retries, duplicate events, a pending score, a day counted twice, week rollover, pause/return, access across accounts and flags disabled. Verify with both Premier students before expansion. No new model calls required.

## Engineering approach

- [ ] Reuse Guided Practice attempt records for the first goal. Keep reward state separate from Practice and Tutor Room sessions, transcripts, raw answers and indicative score feedback. Reuse Today, existing rollout controls and the Community identity model where they fit.
- [ ] Use a small server-owned service and PostgreSQL. Add an idempotent completion record only where a durable recognition or an enrolment must be carried forward. Key it by learner, rule version and eligible period or activity. Test retries and concurrent contributions. Introduce a transactional outbox when notifications or multiple consumers justify it.
- [ ] Snapshot rule versions and campaign calendars. Handle timezone boundaries, delayed feedback and reversals explicitly. Use replayable projections and reconcile them against source attempts. Add independently reversible flags for private goals, cohort invitations and reactions. Preserve historical credit when a feature is paused.

## Peer interaction and safeguarding gates

- [ ] Establish verified cohort membership through Admin or authorised school staff. A shared iGCSE course or a follow is insufficient to establish cohort membership. Apply age eligibility and any required school or guardian authorization separately from student opt-in. Keep unknown eligibility on the private path.
- [ ] Limit content to preset invitations, shared progress and optional preset encouragement. Avoid open messaging, free text, links, uploads, contact discovery and stranger matching. Set invitation cooldowns and caps, honour declines, and use quiet hours when reminders are introduced.
- [ ] Display only the approved alias, shared progress and explicitly permitted celebrations. Keep scores, answers, exact age, schedules, last-seen, personal practice and individual contributions away from other learners.
- [ ] Provide Report, Block and Leave on the shared activity itself. Recheck membership and both directions of block on reads, writes and notification delivery. Cancel pending invitations and prompts on block, withdrawal or cohort removal. Preserve private learning credit and offer a solo equivalent.
- [ ] Extend the existing Community reporting workflow for invitations, reactions and shared activities. Name the moderation owner and safeguarding escalation contact, set response targets and retention, restrict case evidence to authorised staff, and provide a global/cohort pause. Confirm applicable launch-market requirements before a peer pilot.
- [ ] Test out-of-cohort access, withdrawal during a queued invite, repeated declines, blocking an active partner, report confidentiality, screen-reader navigation and an end-to-end escalation drill. Require these gates before launch at any cohort size.

## Pilot decision

Before each pilot, choose a measurement window and eligible cohort. For the first private release, compare qualifying study days and return after a break against a short baseline and collect feedback about clarity and pressure. For later phases, add delayed recall on fresh questions, opt-out reasons, report rates relative to interaction volume, moderation response times and access gaps. Protect small cohorts in reporting. Investigate improving XP with flat learning or rising pressure. Pause social features if blocking, reporting, moderation coverage or cohort isolation fails. Seek explicit approval for the next phase after reviewing the pilot.
