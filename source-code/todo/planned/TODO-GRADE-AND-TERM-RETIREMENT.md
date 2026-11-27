# Retire Grade and Term enrolment

Status **Local rehearsal in progress**

This plan follows the course-only enrolment implementation in `todo/ongoing/TODO-COURSE-ONLY-ENROLMENT.md`. Use that plan for the additive migration and compatibility release. Use this plan to verify the production switch and eventually remove the legacy implementation.

## Target behaviour

- [ ] Assign each learner one course (iPrimary, iLower Secondary or iGCSE) and one or more subjects offered by that course. Keep enrolment history auditable and allow authorised staff to update assignments.
- [ ] Associate learning content with its course and subject. Within that scope, retain textbook, topic and publication version references. A learner enrolled in iGCSE Biology can read its published topics without a Grade or Term assignment.
- [ ] Keep the additional release and eligibility rules for Flashcards, Tutor, generated practice, official question banks, mock exams and formal exams. Require all mapped topics where the feature already requires them. Keep course and subject checks on direct URLs, citations, visuals and API requests.
- [ ] Keep academic grades, marks, examination series and historical assessment results. Preserve the original Grade and Term context of past attempts as read-only history.

## Step 1 — Record the production baseline and rehearse

- [x] Run an anonymised, read-only comparison against production before the additive migration. The 27 November 2026 check found two active learners, both with a clear iGCSE assignment. Each retained access to 22 Biology topics and three Chemistry topics. No learner gained or lost a published topic. There were five historical assessment snapshots and no active timed assessments at the time of the check.
- [ ] Rehearse on an isolated production-shaped copy. Apply migration `0026_course_only_enrolment`, run the built-in read-only preflight and reconcile course and subject assignments, topics, historical snapshots, enrolment history, attempts, wallets and releases. Exercise missing and conflicting course assignments and verify they fail closed.
- [ ] Compare feature eligibility before and after for published textbooks and visual references, released flashcard decks, Tutor topic discovery and practice, generated questions, mock pools and formal exams. Distinguish topic eligibility from feature release. Record any differences by course and subject without learner identifiers.
- [ ] Check all four roles and all three course options. Include overlapping subject names, empty courses, course changes, deep links and denied cross-course calls. Preserve Premier and individual Tutor grants, and AI Coin enforcement.
- [ ] Rehearse backup restoration and the compatibility rollback. Verify an existing timed attempt can resume and submit against its frozen content. Document how to reconcile accounts created or transferred after switching access models.

## Step 2 — Complete and deploy course-and-subject access

- [ ] Verify that the active Admin and Operator forms accept course and offered subjects, and that Parent and Student views use the same enrolment. Keep staff permissions in place.
- [ ] Verify the Admin content readiness screen groups content by course and subject and explains readiness for reading, retrieval, Flashcards, Tutor, practice and formal exams. Disable legacy plan editing when course-only mode is enabled.
- [ ] Check that content intake, publication, retrieval, topic mappings and release diagnostics validate course and subject together. Verify old attempts still show original results and approved sources, with existing privacy and access protections.
- [ ] Prepare a reviewed release covering frontend, API, workers and deployment configuration. Check backup capacity, repeat the production inventory, and choose a window with no active timed assessments or incompatible jobs.
- [ ] Deploy the additive migration and compatibility release with course-only access disabled. Verify the backfill and rerun the read-only comparison before enabling the switch.
- [ ] Enable course-only access after acceptance. Verify live Admin and Operator account screens, Parent history, and a normal Student workflow for reading, Flashcards, Tutor and assessments. Check connected clients where they use AKURU academic data. Record the release, migration, backup and verification results.
- [ ] Observe production for regressions in eligibility, API errors, job failures and support reports. Keep compatibility and rollback available until sign-off.

## Step 3 — Remove legacy application and API paths

- [ ] Inventory and remove active Grade and Term forms, filters, labels, tables, routes, defaults, fixtures and obsolete navigation. Retire or redirect old coverage bookmarks as appropriate.
- [ ] Retire progression and curriculum-plan write APIs, old request and response fields, legacy resolvers and the compatibility flag after the observation window. Check usage before retiring any client-facing contracts and regenerate typed API clients.
- [ ] Remove enrolment-period dependencies in prompts, learner context, Tutor recommendations, study plans, Flashcards, mastery, assignments, reporting, assessments and background jobs. Keep historical readers and references needed to render completed work.
- [ ] Update OpenAPI, seed data, deployment variables, runbooks, user guides, developer docs and connected integrations. Search for legacy vocabulary and review each match so exam series, academic grades and historical records stay intact.

## Step 4 — Archive and clean up the database

- [ ] Inventory legacy progression, curriculum plans and plan-topic rows, and the Grade and Term columns on assessment blueprints and snapshots. Check foreign keys, audit references, historical exports and scheduled jobs before removal.
- [ ] Preserve required legacy records in an access-controlled read-only archive. Verify counts and integrity, and preserve the original period and coverage provenance for historical snapshots before dropping any referenced data. Convert still-active blueprints to course and subject scope with explicit topic filters where required.
- [ ] Write a separate cleanup migration to remove the obsolete operational tables, columns, indexes and constraints once all callers and retention requirements are accounted for. Rehearse against a fresh database and the upgraded production-shaped copy. Verify historical rendering before and after and obtain production approval for the destructive migration.
- [ ] Back up production, apply the cleanup migration, repeat the role and access checks and record the archive and rollback evidence. Close the plan once normal operation has no active Grade or Term dependency and historical records are still readable.

## Local rehearsal evidence

- [x] Upgraded a disposable PostgreSQL database from production's current migration, `0025_student_rollout_coins`, to `0026_course_only_enrolment`. Alembic reported no schema drift.
- [x] Used synthetic fixtures to model two valid iGCSE learners, one conflicting enrolment and one without progression. The migration assigned both valid learners, left the other two unassigned, excluded a draft topic and preserved all five frozen Grade and Term snapshots and both wallet balances. Course-only access denied the conflicted enrolment. The preflight detected the expected topic access changes in these fixtures.
- [x] Ran 81 targeted backend tests in the disposable database and 123 frontend tests against the combined local course-only and Tutor changes. The targeted backend tests include cross-course textbook access, Tutor scope, and snapshot preservation after a course transfer.
- [ ] Reconcile actual production records during compatibility rollout, run the feature-specific acceptance checks, and rehearse recovery from the release backup before enabling course-only access in production. The local rehearsal used synthetic records derived from the production inventory.

## Bundled Tutor changes

- [x] Make Subject chat the only entry point in the Student portal and reject new Topic chats in the API by default. Keep earlier Topic transcripts readable. Prompt students with an active Topic chat to end it before starting a Subject chat.
- [x] Keep topic selection available for topic-specific guided practice and voice tools in the Subject chat.
- [ ] Verify the deployed Topic chat history and end flow, Subject chat across published topics, and recovery of normal Tutor reply times. No Tutor schema migration is required for this change.
