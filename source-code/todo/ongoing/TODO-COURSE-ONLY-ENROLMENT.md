# Course-only enrolment and retirement of Grades and Terms

Status — Ongoing · local implementation enabled and production rollout pending

## Target behaviour

Each Student has one current course, selected from **iPrimary**, **iLower Secondary** and **iGCSE**. Admins continue selecting subjects within the assigned course. Course selection replaces Grade, Term and progression in the account workflow. Parents and Operators see the course where relevant to their role. Historical academic work keeps its original context.

Use published topics in the student's course and enrolled subject as the eligibility boundary for new learning activity. Retain the feature-specific publication, retrieval, release, safety and family-ownership checks. Course assignment does not itself publish content or release a paper, flashcard deck or Tutor capability. This policy replaces term-based mock scope with course-wide practice. Students can still select topics or groups to narrow a mock or practice set. No per-student term replacement is required.

The three course records already exist. Only iGCSE is currently active, the subject catalogue is global, student subjects have no course key, and several services assume iGCSE. Make all three courses assignable once their account and isolation paths pass. A course or subject without published content shows a clear empty state. Adding authoritative material and exam specifications for the other courses is a separate curriculum activity.

## Step 0 — Inventory and approve the access change

- [ ] Inventory active and archived learner accounts, course and subject assignments, current or missing progression, published curriculum plans, textbook editions and topics, active assessments, Tutor grants, flashcard releases and parent assignments. Record counts without exposing personal data in logs or Git.
- [ ] Run a read-only comparison per learner and subject of current eligible topics against proposed course-wide topics. Report added or removed content and dependent decks, Tutor practice and question pools. Review the production comparison before cutover, particularly where a whole subject is already published.
- [x] Agree the treatment of exceptional records. Existing valid iGCSE learners migrate to iGCSE. Flag missing or contradictory course evidence for Admin resolution, with no automatic entitlement expansion for unresolved learners.
- [ ] Inventory references to grade and term in contracts, generated types, API errors, prompts, routes, mock fixtures, seeded data, tests, user guides and connected clients. Preserve unrelated uses such as examination series, awarded grades and historical source metadata.

## Step 1 — Add course enrolment and course-scoped subjects

- [x] Add a single current course association per student and a course-to-subject catalogue. Reuse existing course and subject identifiers and enforce valid course/subject combinations in persistence and service validation. Keep past enrolment changes auditable.
- [ ] Add an expand-only migration and an idempotent backfill. Preserve Student, Parent and staff identities, subject choices and public references. Produce dry-run counts for migrated, skipped and unresolved rows. Keep legacy progression and curriculum tables during rollout.
- [x] Replace active account create/update payloads and portal state with course and subject data. Update Admin and Operator account forms, Parent summaries, student profiles, dashboards, context selectors and route state. Authorize course changes through existing staff permissions. Avoid silent transfers of access when an existing learner changes course.
- [x] Separate assignable course catalogue from content readiness. Seed only confirmed course/subject offerings. Validate zero-content states, same-name subjects in separate courses and course reassignment without cross-course access. Regenerate the API contract. The current local frontend uses the real FastAPI backend.

## Step 2 — Replace Grade & term coverage

- [x] Replace the grade/term coverage resolver with a shared course-and-subject topic resolver. Require a valid enrolment and a published textbook/topic content version. Apply each feature's additional release and retrieval gates. Use distinct errors for an unassigned course, unenrolled subject and unpublished content.
- [ ] Replace **Grade & term coverage** with a course/subject content readiness view. Show published topics and which are eligible for reading, Flashcards, Tutor or assessment, with the reason for any blocker. Remove active grade/term plan editing. Retain existing plan history for historical review.
- [x] Keep Admin question-to-topic mapping and published source references. Verify that questions mapped to multiple topics still satisfy the full eligibility rule. Scope course, subject, textbook, topic and version together so identical subject names or stale IDs cannot grant access to the wrong course.

## Step 3 — Migrate every learning path

| Area | Changes and verification |
| --- | --- |
| Textbooks, visual references and citations | Filter reading, flipbooks and direct source URLs by current course and enrolled subject. Preserve reviewed source roles, printed-page labels, links, accessibility and publishing workflows. |
| Retrieval, Tutor and media | Update text and voice, subject and topic chats, topic discovery, recommendations, guided practice, generated questions, past-paper queues, pinned sessions, approved visuals and evidence retrieval. Preserve individual and Premier release gates, formality restrictions, session isolation and coin metering. Remove curriculum grade and term hints from prompts and use the course and authoritative evidence for difficulty. |
| Flashcards | Update deck discovery, eligibility, mixed sets, assignments and source links. Preserve student mastery, ratings, session history and released versions. |
| Mock exams, practice and official papers | Replace term filters with course, subject and optional selected topics. Make blueprints and paper pools course-aware. Keep Tutor-practice release distinct from complete formal-exam publication. Preserve question selection rules and published scoring, marking schemes, worked answers and evidence. |
| Assessment history and in-flight work | Store course, subject, eligible topic set and provenance in new immutable snapshots. Keep old grade/term snapshots readable. Resume and mark existing attempts against their frozen questions and rubric. Preserve app and worker compatibility during cutover so an active timed exam can finish safely. |
| Study plans, mastery and reporting | Replace progression filters in study plans, weakness diagnosis, recommendations and Parent review views. Keep mastery and attempts isolated per student and correctly attributed to their original course and topic. Keep archived levels readable in Admin exports where relevant. |
| Content operations and exam intake | Make course a validated dimension of textbook and exam intake, search, release diagnostics, evaluation datasets and specifications. Preserve iGCSE Paper 1/2 and regional variants. Verify that inactive or empty courses do not inherit iGCSE material. |
| Staff, AI Coins and connected clients | Preserve Operator role limits, wallet identity, Premier categorisation, quota, audit history and cost reporting. Check deployed OpenClaw or Telegram integrations and planned API contracts for assumptions about iGCSE or term-based eligibility. Reuse course-filtered AKURU APIs for integrations that use academic data. |

## Step 4 — Prove migration and regression locally

- [ ] Test a fresh database and an upgrade from a representative production-shaped database. Verify row counts, referential integrity, idempotent backfill and original assessment readability. Include missing and conflicting course data.
- [ ] Run a role and course matrix covering Admin, Operator, Parent and Student. Include overlapping subject names, cross-course route/API denial, all three course choices, empty content, iGCSE access parity except for reviewed expansion, Premier releases and zero impact on wallets.
- [ ] Exercise textbook and citation access, text Tutor, voice authorization, Flashcards, mocks, formal paper gates and active attempts. Check Parent history, mastery, grade/term-free frontend navigation, responsive account forms and API compatibility. Use fixtures for routine tests.
- [ ] Reconcile architecture, user docs, developer docs and related plans with the final policy. Record which production data and releases are required for meaningful acceptance in each course.

## Step 5 — Production deployment and rollback on OCI

- [ ] Prepare a reviewed Git release. Use the existing production release preflight, encrypted backup and acceptance workflow in [deploy/ubuntu](../../../deploy/ubuntu/README.md). Check available disk for the encrypted database and document backup. Verify the backup and rehearse restoration on an isolated database before production cutover.
- [ ] Run production inventory and access-impact reports read-only. Resolve exceptions and agree the intended topic expansion. Check active assessments and worker jobs, and choose a window that avoids interrupting timed work. Verify release compatibility with frontend, API, workers and connected clients.
- [ ] Deploy the additive migration and compatibility release with course-only access disabled. Backfill and reconcile assignments. Confirm accounts, past papers, documents, textbook versions, attempts and wallets retain expected counts and identifiers. Rehearse the rollout with approved pilot accounts in an isolated environment. The current application switch is global.
- [ ] Verify via the normal role portals and authenticated APIs. Check a course-only Admin enrolment, Parent and Operator views, legacy iGCSE Student reading, flashcards and Tutor, a new practice attempt and an old submission. Check cross-course denial, new-course empty states and Tutor versus formal-paper release gates.
- [ ] Enable course-only access generally after pilot acceptance. Monitor API errors, authorization denials, background jobs, and support issues involving access changes. Record the deployed revision, migration version, backup manifest, anonymised reconciliation results and sign-off.
- [ ] Keep the prior release, legacy rows and compatibility paths available during observation. If acceptance fails, revert the access switch and application release as supported. Reconcile course-only changes made since cutover before serving old logic. If a restore is necessary, review post-backup writes and choose a recovery point explicitly. Schedule removal of legacy write paths and obsolete schema separately, after rollback coverage and historical report access are verified.


## Local implementation evidence

- Migration `0026_course_only_enrolment` and Alembic schema check passed on the local database and on a fresh disposable database. Seeding the fresh database populated the iGCSE subject offerings.
- The local read-only report found two active students, zero unresolved enrolments and zero topic access changes. The local database had no published learning material, so use the report against a representative staging copy before reviewing production entitlement changes.
- The signed-in Admin browser showed all three course choices, the existing learner's migrated iGCSE assignment, and an enrolment editor without Grade or Term fields.
- Local validation passed 698 backend tests with one skip, all 123 frontend tests, typecheck, lint and the frontend build. The final targeted portal-role integration test also passed.
- The PostgreSQL fixtures cover cross-course isolation, subject offering validation, Tutor topic discovery, preservation of older snapshots after course transfer, and account visibility for the four portal roles.
- See the [course-only enrolment guide](../../backend/docs/course-only-enrolment.md) for the feature switch, read-only preflight and rollback procedure. The [portal user guide](../../../user-docs/COURSE-ENROLMENT.md) covers the enabled experience.
