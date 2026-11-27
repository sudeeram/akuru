# Course-only enrolment

Enable the course-only experience with `AKURU_COURSE_ONLY_ENROLMENT=true` after applying migration `0026_course_only_enrolment`. In local development, use the backend's ignored `.env` and restart the API and workers after configuration changes. The distributed configuration defaults to the legacy mode for staged rollout.

## Account and content setup

In Admin **Accounts & enrolments**, edit a learner and choose iPrimary, iLower Secondary or iGCSE. Select any subjects the student needs from that course. Changing the course clears the subject selections in the editor so the Admin can choose the correct ones. Operators can choose a course when creating a Student account. Newly created course-only accounts have no Grade or Term records.

In Admin **Course content readiness**, select a course and subject. Admins can offer a subject from the existing catalogue, then publish its course-specific textbook content and release other materials through the appropriate workflows. The readiness table shows which published topics have passed retrieval preflight, have a released flashcard deck and have a published question mapping. Student-specific Tutor releases, exact evidence, full-paper publication and assessment eligibility still apply.

The migration seeds the existing iGCSE subject offerings and copies the course from unambiguous legacy progression. Other courses can be assigned without subjects while content is being prepared. No subjects or learning content are transferred from iGCSE to another course automatically.

## Access and history

Published textbook topics in the assigned course and enrolled subject are candidates for new practice. Topic focus in Practice and Mock exams narrows the candidate pool and preserves the requirement that every required mapped topic be eligible. A single question mapping on the readiness table does not certify a complete paper for formal exams.

Existing Grade and Term progression and published plan records remain available to the legacy implementation and historical snapshots. New assessment snapshots freeze the course, subject and available topic IDs. In-flight and completed assessments keep their existing questions, results and original snapshot. Older Grade and Term plan writes are disabled in course-only mode.

## Production preparation and recovery

Run `python -m app.course_enrolment_preflight` after the additive migration while the legacy mode remains enabled. The command uses a read-only transaction and reports unresolved enrolments, unmatched subjects and changed topic entitlements by course and subject without printing learner identities. Review the differences and use the Admin diagnostics to resolve exceptions.

Rehearse the cutover on an isolated database with representative published material. The course-only switch is application-wide. Use an isolated pilot environment for validation before enabling it for all learners on the production application. Back up the database and documents, record the preflight counts, and avoid switching during timed assessments.

If rollback is needed, return to legacy mode with the additive schema retained. Review accounts created or transferred under course-only mode first, because a newly enrolled learner has no legacy Grade and Term to fall back to. Existing attempts and records can stay in place. A database restore requires a separate decision about the recovery point and writes made since the backup.
