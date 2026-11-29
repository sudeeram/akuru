# Biology Paper 2 — Step 4 Tutor-practice release

Started: 19 November 2026 (Asia/Colombo)
Release pass completed and verified: 19 November 2026 (Asia/Colombo). The five owner-held items are excluded.

## Authorised scope

Release the eligible reviewed subparts from all 22 supplied Biology 2B/2BR papers while the owner works on the five held review items. Those five are explicitly excluded even if their status changes during this pass. Preserve prior withdrawals, reviewed content/approval/confidence and formal-exam publication state. No paid model calls are needed.

Release uses the existing revision-checked, CSRF-protected per-subpart Admin action. Before enabling a release, check current approved source findings above 75%, exact evidence, published curriculum chunk/version/hash and mapping, supplied shared/part context and previous-answer dependencies. Existing live releases are reused. No confidence or review-status writes are included.

## Required contract fix

The release request incorrectly required a nonempty subpart label, although the review model uses an empty label for a genuine unlettered whole question. This affects November 2024 2B Q5, January 2023 2BR Q7 and November 2021 2B Q5. Do not invent a lettered subpart to bypass validation.

Commit `36b0f97c15d8127bafc8a10e3dde78a537198659` permits the existing whole-question identity while retaining a required label field, its length limit, permissions, revision checks, source/curriculum/visual gates and answer protection. It also displays a whole question without empty parentheses in Tutor practice. Generated OpenAPI was updated; frontend types are unchanged. **56 backend tests passed**, including whole-question selection/reveal, CSRF/revision/confirmation protection and existing Tutor/workflow regressions. API contract freshness check passed. Only the four fix/test/contract files were committed and pushed; unrelated local changes are excluded.

The backend-only deployment requires a fresh encrypted backup and a brief API/worker restart; no schema migration, frontend build or data reset is needed. Deployment and final release results are recorded below.

Private plans, source confirmations, receipts and before/after snapshots remain in ignored `tmp/biology-paper2-step4/`.

## Production release results

| Paper | Current Tutor releases | Step 4 |
|---|---:|---|
| [2025-JUNE-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/8f5efb85-51ba-4f09-8003-ec3569f8f13d) | 30/30 | complete |
| [2025-JUNE-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/eea024fe-978f-4392-b330-c0011201cf63) | 31/31 | complete |
| [2024-NOVEMBER-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/bf241e09-ca11-4f14-afee-5f8fc0b332c6) | 29/29 | complete |
| [2024-JUNE-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/16482b69-6e93-41ef-a3e4-b6b988779cab) | 32/32 | complete |
| [2024-JUNE-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/1e947ce0-7633-4207-9b4b-1a2ad9c25981) | 29/31 | attention |
| [2023-NOVEMBER-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/d1c98f7b-4939-4a2a-bb78-d853e5567404) | 32/32 | complete |
| [2023-JANUARY-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/e4643895-278b-4018-b8fa-e837dcc3cd0f) | 30/31 | attention |
| [2023-JANUARY-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/367ab4b0-414c-4a60-ac4c-c8e017e206b2) | 27/27 | complete |
| [2022-JUNE-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/73923b6c-b6dc-46cb-a822-d645449d0953) | 30/30 | complete |
| [2022-JUNE-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/60249de6-31ca-4cfc-900a-d4b1a3867eea) | 31/31 | complete |
| [2022-JANUARY-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/14ca75e0-ba7a-472a-bcd5-4657e00878f0) | 33/33 | complete |
| [2022-JANUARY-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/4f0802a5-d0c8-422f-9b76-bde08aa90a86) | 31/31 | complete |
| [2021-NOVEMBER-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/a5fd2c0d-43ec-4894-beae-988f4b33fd0b) | 33/33 | complete |
| [2021-JUNE-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/b61cda20-9131-458b-925a-ab722f0b74d3) | 38/38 | complete |
| [2021-JANUARY-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/9fcabbd0-8901-4fe8-93ae-4635c7152eba) | 30/30 | complete |
| [2021-JANUARY-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/cef70f70-b102-4c5a-a8ba-295621719315) | 34/35 | attention |
| [2020-NOVEMBER-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/a2620c45-0a45-4b16-a03f-e19301f79abb) | 29/30 | attention |
| [2020-NOVEMBER-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/18fc8082-05c6-424c-890f-9537cfb42602) | 29/29 | complete |
| [2020-JANUARY-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/983c54c3-5c43-473d-b766-813b7d20540b) | 31/31 | complete |
| [2020-JANUARY-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/6d92b29a-b021-4a76-b83e-e19ae188d9a6) | 31/31 | complete |
| [2019-JUNE-2B](https://akuru.magicalinternational.com/admin/exam-documents/review/5fe10f42-6989-470c-9bc3-8f00f2f5fd48) | 34/34 | complete |
| [2019-JUNE-2BR](https://akuru.magicalinternational.com/admin/exam-documents/review/83351425-2398-4763-ab4b-6621e9456e63) | 33/33 | complete |

Final authenticated readbacks: **687/692 current Tutor releases**, including **627 newly enabled releases**. **18/22 papers** have Step 4 fully complete. Existing releases are preserved; no held item was included in our write requests. No paid model calls or formal-exam publication.

The five owner-held subparts remain excluded from this release pass: June 2024 2BR Q2(b)(ii)/Q3(b), January 2023 2B Q3(b)(ii), January 2021 2BR Q2(b)(ii), and November 2020 2B Q2(a)(ii). Their other eligible siblings are released independently. Their four papers correctly remain amber until the held items are completed and separately released.

## Deployment and verification

Backend fix `36b0f97c15d8127bafc8a10e3dde78a537198659` deployed with a fresh encrypted backup. Deployment took 298 seconds (284 seconds backup); schema check found no new operations. API, worker, HTTPS/security headers, route fallback boundaries and normal release acceptance passed. No frontend rebuild or migration. Server evidence: `/data/akuru/release-evidence/deployed-36b0f97c15d8127bafc8a10e3dde78a537198659-20261119T132019Z.txt`.

Production verification checks enabled/current release IDs, preservation of previous live releases, exclusion of held subparts from our receipts, stable question inventories/70-mark totals, unchanged review data and formal-exam state. Local whole-question/Student-flow and existing Tutor/workflow regressions passed (56 tests); API contract freshness passed. The Student UI was exercised by local integration tests; production checks used authenticated Admin APIs without creating real Student attempts.

Existing Student enrollment, coverage, cohort/pilot and access restrictions still apply. Releasing a question does not broaden those permissions. Students can request matching released questions through the existing Tutor chat; this does not publish a complete formal exam.

## Subsequent June 2024 2BR clarification

The owner subsequently approved the two outstanding source interpretations. The [adjudication record](2026-11-19-june-2024-biology-2br-owner-adjudication.md) confirms that Q2(b)(ii) and Q3(b) are updated and released, bringing that paper to 31/31 with Steps 3/4 complete. The earlier five-held-item figures above are historical; only the three drawing-answer tasks remain outside this update.
