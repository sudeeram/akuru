# Pearson Edexcel iGCSE Biology past-paper intake

Created: 2026-11-04
Status: ongoing; local intake assessment completed.
Started: 2026-11-04.
Completed: not completed.

## Objective and scope

Bring the supplied **linear Pearson Edexcel International GCSE Biology 4BI1 (2017 specification)** papers into AKURU using the existing Chemistry review workflow. Students should eventually be able to practise approved original papers, receive source-backed answer feedback, ask released questions in Tutor chat and take mocks selected from their cumulative published topic coverage. These are separate release decisions; a draft import alone enables none of them.

Sources: ignored `pastpapers/igcse/biology/`. Evidence: [intake assessment](../../docs/biology-pastpaper-intake-assessment.md) and [all-file inventory](../../docs/biology-pastpaper-inventory-2026-11-04.csv).

Baseline: **132 PDFs / 3,723 pages / 44 candidate paper sets / 369 top-level question candidates**. 44 papers, 44 final schemes, two additional provisional schemes, 42 report files. All paper-total markers reconcile, but no question/subpart semantic review has been completed by this audit. The January 2020 report cover discrepancy has been resolved by an exact-source body comparison; two June 2021 reports are absent.

Apply [iGCSE intake standard 1.3.0](../../../guidelines/pastpapers/igcse/README.md), its [batch checklist](../../../guidelines/pastpapers/igcse/extraction-checklist.md) and the [shared conformance backlog](../planned/TODO-IGCSE-PASTPAPER-ANALYSIS.md). Reuse existing review, confidence/provenance, scoring and publication functionality; do not create a parallel Biology assessment implementation. Complete necessary shared work with reference cases rather than declaring the whole conformance backlog complete.

## Completed preparation

- [x] Open all 132 PDFs, extract all-page text diagnostics, calculate hashes and compare cover identities.
- [x] Catalogue 13 supplied sessions: 26 standard and 18 regional paper sets.
- [x] Reconcile 44 paper totals and identify 369 top-level question-total markers.
- [x] Identify provisional schemes, missing reports, case differences and January 2020 report conflict.
- [x] Inspect representative rendered question, scheme and report layouts and record limitations.
- [x] Compare existing Chemistry scripts, Admin review import contract and extraction guidelines.

## Step 0 — Establish the authoritative Biology catalogue

- [x] Move this plan to `todo/ongoing` when implementation starts; record start date and update the index.
- [x] Create a reproducible, read-only subject-aware catalogue adapter; accept case variations in folders and filenames. Retain originals unchanged, relative paths and SHA-256 hashes.
- [x] Use an identity key including awarding body, course, subject, qualification/specification issue, year, series, component and regional variant; retain source document versions and final/provisional status.
- [x] Verify all candidate sets against internal source headings, not filenames alone. Handle 4SD0 co-listed covers without creating duplicate Biology questions.
- [x] Resolve January 2020 `PaperBR`: accept question/scheme as 2BR only after recorded source checks; quarantine the report whose cover says 2B until authoritative verification. Missing or ambiguous reports must not block safe review of exact question/scheme pairs.
- [x] Use the June 2021 final Results schemes as authoritative after comparison; retain the two provisional schemes as historical/nonactive. Record missing reports explicitly and allow later attachment.
- [ ] Check Pearson's actual session/variant availability before calling any unsupplied year or component missing. No other downloads are assumed required by this inventory.

Acceptance: all 132 files have a recorded disposition; no silent overwrites, merged variants or inferred report pairings.

## Step 1 — Establish specification and Biology readiness

- [ ] Obtain the official 4BI1 specification from Pearson, record issue/hash/applicability, and review/publish it as an authenticated Student reference using the existing workflow.
- [x] Verify Paper 1B/1BR: 120 minutes, 110 marks; Paper 2B/2BR: 75 minutes, 70 marks. Check existing generic timer logic; remove any Chemistry-specific assumption where needed.
- [ ] Preserve Paper 2's access to all specification content, including bold B statements; do not treat it as only the textbook's later units.
- [ ] Verify current published Biology textbook, six groups, 22 topic identities/content versions, and actual cumulative student coverage. Do not grant or alter child coverage as part of source intake.
- [ ] Prepare a reviewed specification-statement-to-topic crosswalk, keeping unclear/missing coverage explicit. Record stable topic references and original visual-reference printed-page evidence where available; do not rely on mutable reflow page numbers.
- [ ] Use disposable/local fixtures for import tests. Record production prerequisites read-only before proposing any production write.

Acceptance: qualification and source versions are explicit; specification coverage is distinct from topic availability and school term coverage.

## Step 2 — Generalise and validate the extraction/import adapter

- [x] Parameterise the existing Chemistry catalogue/pilot/draft-bank scripts or provide a shared adapter for 4BI1 and B/BR components; retain Chemistry regression behaviour.
- [ ] Use native text/layout first, render source pages, and apply targeted OCR or vision to necessary image regions. Classify blank/answer-space pages separately from extraction failures.
- [ ] Detect labels/geometry, nested part boundaries and cross-page context; do not split only at mark lines or copy a hard-coded Chemistry question count.
- [x] Reuse the supported unreleased draft-bank contract and exact source-hash checks. Add dry-run validation, stable references, safe retry receipts and expected-revision conflicts without bypassing Admin APIs.
- [x] Record precise question/scheme/report provenance independently: native/OCR method, actual model identity when known, guideline/profile/schema/prompt versions, timestamps and inspected regions. Keep unknown identities unknown.
- [x] Add only migrations proven necessary by a contract gap; otherwise reuse existing tables/APIs. Document any unsupported structure and hold automatic marking instead of flattening it silently.

Acceptance: Biology proposals validate locally; malformed, cross-subject, wrong-series, wrong-variant and stale-hash payloads fail closed.

## Step 3 — Build the June 2025 standard-paper pilot

- [x] Process **all questions/subparts of 1B and 2B** with their exact final schemes and reports. Regional sources are outside this first pilot, not outside the eventual scope.
- [ ] Preserve original source PDF pages, printed labels, question totals, shared stems, passage context, complete A–D choices, tables and response slots.
- [ ] Propose focused diagram/photo/graph/table crops before Admin review. Attach at the appropriate shared/question/subpart scope; retain labels outside the figure, arrows, scale bars, axis titles/units/ticks and complete grids.
- [ ] Keep intended blank graphs, drawing spaces and tables blank. Preserve image resolution/aspect ratio and measurement scale; do not calculate measurements from an arbitrarily resized display crop.
- [ ] Extract actual marking points and instructions into each part, including any-N caps, alternatives, linked explanations, duplicate credit, tolerances, units and maximum marks. Link evidence as well as populating rules.
- [ ] Extract relevant report guidance with exact question/subpart association and continuation pages. Keep handwriting, examiner annotations, candidate answers and awarded marks distinct. Preserve uncertain spans and originals; do not convert wrong candidate examples into accepted answers.
- [ ] Propose Biology-only topic mappings using reviewed content and specification crosswalk; provide stable topic evidence and original printed-page references where available. Flag incidental word overlap and cross-topic dependencies.
- [x] Attach per-question/per-subpart accuracy-confidence estimates and reasons, independently for paper, scheme and report. They are estimates, not measured correctness; missing/unchecked evidence must be visible. Keep dedicated accuracy-page sorting and existing approvals independent.

Acceptance: every part and mark is accounted for, every essential visual is reviewable, and every uncertain source/rule has a located issue. No automatic approval.

## Step 4 — Stage and review through AKURU Admin

- [ ] Dry-run the pilot against local/disposable data and compare the staged proposal with the supported API contract.
- [x] With an explicit production intake instruction, back up and upload the two question papers, exact schemes and reports through authenticated Admin APIs; create only unpublished review workspaces/proposals. Save receipts and exact version/hash associations.
- [ ] Confirm Biology is discoverable in the existing exam-paper workspace and dedicated accuracy page. Show linked/unlinked evidence, subpart approvals, draft saves, visual statuses and toast feedback using existing UI behaviour.
- [ ] Prepopulate proposed visual descriptions, mapping reasons, rubric points and report associations for Admin verification. Do not require repeated manual evidence linking when exact links already exist.
- [ ] Let Admin save incomplete reviews and resume, approve subparts independently, and reopen corrections without silently overwriting approved content. Use existing optimistic revision controls.
- [ ] Review all pilot questions and subparts; obtain content/visual/rubric approval and separately record automatic-marking readiness. Unsupported drawings, measurement or conditional rules remain manual-only.
- [ ] AI-generated worked answers are optional, clearly labelled, confidence/provenance recorded and reviewed before use. Agree any paid generation/evaluation budget before making calls; source intake must work without paid AI.

Acceptance: the Admin can fully inspect and correct the pilot in AKURU. Neither source import nor high confidence implies Student release.

## Step 5 — Validate and release Student workflows

- [ ] Reconcile full paper completeness and totals after review, bind exact approved schemes, and publish only when all required parts are ready. No partial paper may masquerade as a complete original-paper exam.
- [ ] Verify authenticated enrolled Students can access released references/papers only as permitted; hide scheme answers, report examples and worked solutions during formal attempts.
- [ ] Test an original-paper attempt for each component, including 120/75-minute timing, saved answers, resume/expiry/submission, drawing/manual workflows and authorized feedback reveal.
- [ ] Test a cumulative-coverage mock using eligible reviewed parts only; all mapped topics and prerequisite context must be covered. Hold unsupported parts back and explain insufficient eligible material.
- [ ] Release selected self-contained parts separately to Biology Tutor chat; check subject/topic eligibility, image presentation, approved answers, exact scheme feedback and source-backed report advice. Check Biology tutor release/pilot expiry separately: importing papers does not extend it.
- [ ] Verify individual learner scoring/mastery histories and family isolation, including Laura/Roshinika and another-family fixture; do not create shared performance state.

Acceptance: an end-to-end original paper, coverage-filtered mock and released Tutor question pass, or each unavailable workflow is explicitly held back with an actionable reason. No claim of full launch while required checks remain open.

## Step 6 — Expand the remaining standard-paper collection

- [ ] After pilot acceptance, process **June 2024 1B/2B**, then remaining standard series in controlled session batches, preserving exact paper identities and review gates.
- [ ] Account for all **26 standard papers total**, including the two pilot papers. Use final June 2021 schemes and mark its reports unavailable; permit later report additions without rewriting frozen attempts.
- [ ] Produce per-batch counts, source receipts, confidence distribution, unresolved issues and manual review effort. Import as drafts and prioritize low-confidence/complex parts; sample-check higher-confidence results as well.
- [ ] Do not reimport or replace Chemistry workspaces, previously reviewed Biology questions or existing Student histories.

## Step 7 — Add regional sources safely

- [ ] Pilot June 2025 **1BR and 2BR**, then process the other regional sources in session batches: **18 regional papers total**.
- [ ] Keep regional and standard components distinct even where the syllabus is shared. Never attach a standard scheme/report simply because its year/subject match.
- [ ] Resolve or leave quarantined the January 2020 disputed report; record the final disposition. No invented matching report.
- [ ] Track possible repeated concepts without discarding distinct official source questions. Ensure UI labels and mock provenance distinguish regional variants.

## Step 8 — Regression gates, documentation and controlled rollout

- [ ] Add catalogue fixtures for case differences, PaperBR filenames, ambiguous report identity, provisional/final schemes, co-listed 4SD0 covers and absent reports.
- [ ] Add extraction fixtures for organism diagram labels/scale bars, graph axes, table continuation, multiple-choice boundaries, handwritten report examples, practical-method marking and any-N explanation caps.
- [ ] Run existing Chemistry and generic security regressions: authentication, Admin-only imports, CSRF/rate limits, family isolation, unauthorized assets, stale revisions, duplicate imports and private answer leakage.
- [ ] Verify biological notation (CO₂/O₂, powers, magnification, µm/mm, percentages and ratios) and calculation tolerances against source evidence; distinguish examiner-approved alternatives from supplementary teaching.
- [x] Update user/developer docs with actual Biology upload/review/release navigation and unsupported/manual workflows.
- [ ] For any code release, run backend/frontend tests, API-contract checks and production build, then commit/push/deploy only with rollout authorization; back up first, apply only required migrations and verify HTTPS/service/access gates.
- [ ] Record source-data imports and code deployments separately. Save non-secret evidence; keep PDFs, crops, student data, credentials and extracted licensed content out of Git.
- [ ] Reconcile final dispositions for 44 paper sets and all 132 supplied files; mark this plan completed only when accepted scope is delivered or explicit deferred items are moved to another plan.

## First implementation action

Start with **Step 0: authoritative Biology catalogue and exception handling**, then Step 1 and the June 2025 standard pilot. No need to manually reformat every source or upload all 132 files first. Admin review begins once the pilot's populated draft workspaces are ready; extraction and proposals should minimize repetitive manual work without removing human release decisions.


## Implementation evidence — 2026-11-04

- Shared native-layout builder and authenticated resumable importer implemented; [runbook](../../docs/pearson-biology-intake.md).
- All 44 local banks validate: 369 questions, 1,711 subparts, 4,726 source marking-point proposals. All question/subpart mark totals reconcile. These are extraction proposals, not 369 approved source comparisons.
- June 2025 1B/2B pilot uploaded via Admin APIs: 16 questions/76 subparts; saved records checked against local proposals. Exact paper/scheme/report companions attached; all remain unapproved and manual-only for marking.
- Official 4BI1 specification downloaded and verified as Issue 3 (56 pages); reference review/publication and an approved specification-topic crosswalk remain separate work.
- Native answer/guidance table columns, missing source numerals, repeated continuation question labels, full-question allocations, MC option retention, conservative topic hints and interrupted-save recovery are handled with synthetic regression cases.
- No paid AI calls, automatic approvals, Student releases or child-coverage changes are part of this intake. Manual crop/rubric/report/coverage acceptance remains open; do not mark the whole roadmap complete on draft ingestion alone.

- Subsequent source comparison resolved the January 2020 report identity: all six discussions match 2BR. The exact three-hash exception and original cover discrepancy are retained in [the review](../../../guidelines/pastpapers/igcse/reviews/2026-11-04-biology-january-2020-2br-report-identity.md). Final source intake therefore uses 130 exam PDFs, with the two provisional schemes remaining nonactive.

## June 2025 standard source-comparison acceptance — 2026-11-04

- [x] Compare 1B/2B question and scheme renders, all 22 existing question crops, typed examiner commentary and exact subpart/physical report continuation ranges; inspect selected handwritten examples without claiming a complete literal transcript.
- [x] Correct decimal splitting, non-credit rubric preambles, gap-fill continuation text, calculation/rubric guidance and missing/nonspecific report associations through Admin APIs. Replace the clipped Q7 blood-component fragments with one complete inspected crop.
- [x] Record and read back 16 append-only accuracy assessments for 76 subparts; preserve import-time extraction history and all approval/release/coverage decisions.
- [x] Add generic synthetic regressions and update extraction guidelines. Backend verification: 367 passed, one skipped.
- [ ] Admin adjudication: 1B Q4(b)(ii) paper/report three marks versus scheme four; 2B Q6(b)(i) scheme says three points versus two-mark allocation. Both remain manual-only.

Result: 14/16 questions and 74/76 subparts exceed 70%. Source fidelity confidence is separate from approval and executable scoring. See [the dated audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-04-june-2025-biology-source-comparison.md). Other papers remain preliminary extraction drafts; the remaining roadmap/manual release gates stay open.


## June 2024 standard source-comparison acceptance — 2026-11-04

Started/completed this comparison batch: 2026-11-04. Whole roadmap remains ongoing.

- [x] Apply the reusable 1.4.0 source-comparison guideline to standard 1B/2B: 16 questions, 77 subparts, 180 marks; inspect all question/scheme renders, 31 saved crops, typed report commentary and 29 selected report renders.
- [x] Correct missing gap words, MC answers, notation/arrows, criteria/calculation guidance and subpart report links; replace five incomplete diagrams and assign relevant visuals per subpart through revision-protected Admin APIs.
- [x] Append and read back source-bound confidence assessments: 16/16 questions and 77/77 subparts above 70% (also above 75%); ranges 80–94% / 85–94% for 1B/2B. These are source-fidelity judgements, not measured correctness rates.
- [x] Verify six source hashes, five exact crop byte comparisons, current assessment revisions/hashes and unchanged Chemistry 1C/June 2025 Biology workspaces. Focused Biology/Chemistry intake tests: 47 passed.
- [ ] Admin acceptance remains required, including visual/coverage decisions and manual-only scoring limitations; see report wording issues at 1B Q9(b)(ii), 2B Q6(b)(iii), and original-scale measurement at 1B Q1(b)(i).
- [ ] At the end of this June 2024 batch, 40 papers remained for source comparison. Continue in verified catalogue session batches; there are no June 2023 sources in the local collection (2023 sources are January/November). Existing preliminary extraction percentages must not be raised without equivalent source checks.

See [the June 2024 audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-04-june-2024-biology-source-comparison.md). This is a production source-data update only; no app deployment, restart, paid AI call, question approval or Student release.


## June 2025 regional source-comparison acceptance — 2026-11-04

Started/completed this comparison batch: 2026-11-04. Whole roadmap remains ongoing.

- [x] Source-compare 1BR/2BR separately from their standard counterparts: 16 questions, 80 subparts, 180 marks. Inspect all rendered question/scheme pages, all 30 saved crops, typed examiner commentary and 19 selected report renders.
- [x] Restore calculation/MC/rubric text, continuation criteria, ranking slots, table geometry/blank cells, relevant subpart visuals and exact report ranges through revision-protected Admin APIs.
- [x] Append 16 source-bound accuracy assessments. 15/16 questions and 79/80 subparts exceed 70% (also exceed 75%); 1BR range 80–94%, mean 90.6%; 2BR range 70–94%, mean 90.5%. Estimates are not measured accuracy or Admin approval.
- [x] Local intake regression tests: 47 passed. Production read-back passed: six source hashes, 16 current assessments, 30 unchanged crop byte comparisons and all five protected workspaces. Evidence is recorded in the batch audit.
- [ ] Admin adjudication/acceptance: 2BR Q6(b)(iii) two-point prose versus three-mark allocation; source wording errors at 1BR Q3(b)(i), Q8(c)(i), and 2BR Q1(b). All parts remain unapproved/manual-only; no Student release or coverage change.
- [ ] Continue the remaining 38 papers after these six source-compared papers. Do not raise preliminary confidence without equivalent source checks; the roadmap release and manual-review gates remain open.

See [the regional audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-04-june-2025-regional-biology-source-comparison.md). No application deployment/restart or paid AI calls were needed for this production source-data update.


## November 2024 standard source-comparison acceptance — 2026-11-04

Started/completed this comparison batch: 2026-11-04. Whole roadmap remains ongoing.

- [x] Compare 1B/2B paper/scheme renders, all 21 saved crops and all 15 narrative report discussion pages: 16 questions, 74 subparts, 180 marks.
- [x] Restore lung and cloning gaps, hormone-table criteria, numeric prefixes/decimals, genetic-diagram continuation and practical criteria; reconstruct tables and formulae, and bind report paragraphs to their actual subparts.
- [x] Replace two sets of partial crops with complete inspected visuals: 1B Q3 dog diagram and 2B Q4 sweating graph with its key. Preserve original assets and assign relevant visuals per subpart.
- [x] Append and read back 16 source-specific accuracy assessments: 16/16 questions and 74/74 subparts above 70% (also above 75%). Subpart ranges 85–92% / 80–92%; means 90.5% / 90.7% for 1B/2B. Estimates are source-fidelity judgments, not approvals or measured accuracy.
- [x] Focused Biology/Chemistry intake regressions: 47 passed. Final production verification passed: six source hashes, 16 current assessments, 21 unchanged crops, two exact replacement crops and seven protected workspaces.
- [ ] Admin acceptance: inspect conditional/scoring rules, especially 2B Q1(c) point-numbering ambiguity and Q2(d)(ii) one-per-grain caps; original-scale measurement at 1B Q7(b)(i), scheme alternative at Q4(c)(ii), and mislabelled report references at Q8(b)(ii)/Q9(c)(iii). All parts remain unapproved/manual-only.
- [ ] Continue the remaining 36 source-comparison papers; the next most recent batch is June 2024 regional 1BR/2BR, followed by November 2023 standard 1B/2B. Do not treat draft ingestion or confidence as Student release.

See [the November 2024 audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-04-november-2024-biology-source-comparison.md). This batch updates production source data only; no application deployment/restart, paid AI calls, question approval or Student release.


## June 2024 regional source-comparison acceptance — 2026-11-08

Started/completed this comparison batch: 2026-11-08. Whole roadmap remains ongoing.

- [x] Source-compare existing 1BR/2BR drafts against exact paper/scheme/report PDFs: 16 questions, 77 subparts, 180 marks. Inspect all question/scheme contact sheets, 36 saved crops, typed report commentary and 40 selected report renders.
- [x] Correct criteria, MC answers, decimal/standard-form calculations, notation, table contexts and exact subpart report ranges through authenticated revision-protected Admin APIs. Replace eight incomplete or uncaptioned diagram/photo groups; assign applicable visuals to subparts.
- [x] Append and verify all 16 current source-specific assessments. 13/16 questions and 74/77 subparts exceed 70% (also exceed 75%). Subpart estimates range 70–92%; means are 87.8% / 86.6% for 1BR/2BR. Historical extraction metadata is retained; these are source-fidelity estimates, not empirical accuracy or approvals.
- [x] Verify six source checksums, eight production crop files byte-for-byte, current assessment revisions/hashes and unchanged protected Chemistry workspace. Focused Biology/Chemistry intake/staging tests: 51 passed.
- [ ] Admin adjudication: 1BR Q7(b)(ii) report's lowest-risk group contradicts its graph/scheme; 2BR Q2(b)(ii) intermediate decimal/report multiplier errors; 2BR Q3(b) scheme says no age information despite the table's mean ages. These three subparts remain at 70%; all 77 parts remain manual-only and unapproved.
- [ ] Complete Admin content/visual/coverage acceptance and separate scoring/Student-release gates. Source comparison does not grant release or curriculum coverage.
- [ ] Continue the remaining 34 of 44 source-comparison papers. November 2023 standard 1B/2B is the next proposed chronological batch.

See [the June 2024 regional audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-08-june-2024-regional-biology-source-comparison.md). This batch changes production source data only; no app deployment, restart or paid API calls were needed. Unrelated locally developed application features were not deployed.

## November 2023 standard source comparison and AI review — 2026-11-08

Started/completed this batch: 2026-11-08. The overall roadmap remains ongoing.

- [x] Source-compare existing 1B/2B workspaces: 16 questions, 77 subparts, 180 marks; verify all six production PDF checksums, all question/scheme source sheets and all 11 narrative report pages.
- [x] Correct tables, eight bacteria blanks, chemical/standard-form notation, exact scheme-block links, calculation alternatives and subpart-specific report summaries. Preserve source-conflict notes and historical extraction/provenance records.
- [x] Inspect and save 19 reviewed question crops plus one private official model-answer diagram. Verify all 20 production files byte-for-byte and scope question images to relevant subparts.
- [x] Check published Biology evidence: 74 supported subpart mappings; three sterilisation subparts remain partial/uncertain rather than asserting complete textbook support. Do not invent stable textbook page references.
- [x] Append 16 current source-specific accuracy assessments: 15/16 questions and 76/77 subparts above 75%; one publisher-source contradiction deliberately stays at 70%. These estimates are not empirical accuracy or human approval.
- [x] Run guarded AI review and retain the three genuine subpart blockers: 1B Q4(a) report contradiction, Q3(b)(ii) missing approved worked graph, Q5(b)(i) missing approved worked genetic-cross illustration. Scoring remains manual-only; Student release stays separate.
- [x] Fix false table-image requirements caused by “suitable”/“notable”; retain true diagram/table gates and add four regression cases. Focused tests: 74 passed.
- [x] Deploy fix `b3357ab` after encrypted backup and pass production acceptance. Re-run AI policy/read-back checks: **13/16 questions and 74/77 subparts AI-approved** (1B 7/10 and 42/45; 2B 6/6 and 32/32). Twenty crop bytes, current accuracy hashes and five protected workspaces verified; unauthenticated protected APIs return 401. Adjacent review/answer-visual tests add 21 passes, **95 relevant tests** total.
- [ ] Admin adjudication of 1B Q4(a), approved worked illustrations for Q3(b)(ii) and Q5(b)(i), plus any remaining coverage acceptance/scoring/Student-release gates.
- [ ] Continue the remaining **32 of 44** source-comparison papers. This completes the November 2023 standard batch, not the entire historical collection.

See [the November 2023 audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-08-november-2023-biology-source-comparison.md). No paid API calls; unrelated local frontend work is excluded from the release.


## January 2023 standard source comparison and AI review — 2026-11-08

Started/completed this batch: 2026-11-08. The overall roadmap remains ongoing.

- [x] Source-compare existing January 2023 standard 1B/2B workspaces: **16 questions, 78 subparts, 180 marks**. Verify six production source checksums and optimistic revisions; inspect all question/scheme sheets, 31 old crops and 11 narrative report pages.
- [x] Correct structured tables, answer blanks, notation, exact scheme associations, report summaries and source-bound same-subject topic mappings. Manually resolve parser omissions/cross-question contamination caused by multiline scheme labels; preserve original source anomalies and historical extraction metadata.
- [x] Save 27 reviewed question visuals and one private official septum-answer crop; scope images to relevant parts. Verify all 28 production crop files byte-for-byte against source renders.
- [x] Append 16 current source-specific accuracy/provenance assessments: **13/16 questions and 75/78 subparts above 75%**, mean subpart estimate 88.6%. Keep three publisher-source conflicts at 70%; estimates are not empirical accuracy or human approval.
- [x] Run guarded production AI policy: **11/16 questions and 73/78 subparts AI-approved** (1B 6/10 and 43/47; 2B 5/6 and 30/31). Verify current content hashes, full assessment read-back, historical extraction metadata and seven protected workspaces.
- [x] Pass 73 focused local intake/review/accuracy/AI-policy tests. No paid model calls, app deployment, restart or migration; source corrections use authenticated Admin APIs.
- [ ] Admin adjudication: 1B Q3(a)(i) saturated-versus-total-fat scheme conflict, Q6(c)(i) sucrose/osmosis report conflict and Q7(c) prey-versus-predator report conflict.
- [ ] Approved worked-answer illustrations for 1B Q4(b)(i) plotting and 2B Q3(b)(ii) genetic cross. Keep manual-only scoring and independent Student-release gates.
- [ ] Harden the generic scheme parser for multiline question labels with January 2023 regression fixtures; current source-data corrections do not fix the parser itself.
- [ ] Continue the remaining **30 of 44** source-comparison papers; next chronological batch: January 2023 regional 1BR/2BR.

See [the January 2023 audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-08-january-2023-biology-source-comparison.md). Unrelated local application changes were preserved and not deployed.


## January 2023 regional source comparison and AI review — 2026-11-08

Started/completed this batch: 2026-11-08. The overall roadmap remains ongoing.

- [x] Source-compare existing January 2023 regional 1BR/2BR workspaces: **18 questions, 72 subparts, 180 marks**. Verify six production PDF checksums and current revisions; inspect all question/scheme sheets, 30 old crops and nine question-specific narrative report pages.
- [x] Reconstruct structured tables, seven chemical-coordination blanks, six micropropagation blanks and the photosynthesis equation slots. Preserve intended answer spaces and source units; correct exact scheme links, continuation criteria, calculation ranges and report associations.
- [x] Save 28 reviewed, source-only question crops with complete labels, scales, keys, arrows and captions; scope them to relevant parts. Keep original-scale PDF access as the measurement requirement, blank grids blank, and model answers separate.
- [x] Check mappings against 22 current published Biology topic evidence sets, including Topic 12 for plant chemical coordination. No invented permanent textbook-page references.
- [x] Append 18 current accuracy/provenance assessments: **16/18 questions and 70/72 subparts above 75%**, mean estimate **88.5%**. Two official-source conflicts stay at 70%; historical extraction metadata preserved. These are estimates, not empirical accuracy or human approval.
- [x] Apply guarded AI policy: **14/18 questions and 67/72 subparts AI-approved** (1BR 8/11 and 41/45; 2BR 6/7 and 26/27). Verify full read-back, current accuracy hashes, all 28 crop files byte-for-byte and nine unchanged protected workspaces.
- [x] Pass 73 focused local tests; verify both protected APIs return 401 without authentication and both accuracy frontend routes return 200 over verified HTTPS. No paid model calls, deployment, restart or migration needed for these Admin API data updates.
- [ ] Admin adjudication: 1BR Q3(b)(iii) scheme/report egestion-versus-excretion exception; 2BR Q3(b) report's least-variable species contradicts its source table.
- [ ] Approved worked-answer illustrations: 1BR Q3(b)(i) pyramid, Q5(b) graph and Q8(b)(iii) genetic cross. Maintain separate manual scoring and Student-release gates.
- [ ] Include regional Q7(c)(ii)'s multiline scheme label and Q2(b)(ii)'s continuation criterion in future generic-parser regression work; source-data corrections alone do not harden the parser.
- [ ] Continue the remaining **28 of 44** source-comparison papers. Next supplied chronological batch: June 2022 standard 1B/2B, then regional 1BR/2BR.

See [the January 2023 regional audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-08-january-2023-regional-biology-source-comparison.md). Unrelated local application work was not deployed.

## June 2025 curriculum-mapping follow-up — 2026-11-09

Started: 2026-11-08. Completed mapping pass: 2026-11-09. Approval/release follow-up remains open.

- [x] Compare all four June 2025 Biology papers against 22 currently published topics: **32 questions, 156 subparts**. Save **155 Supported** mappings with specific reasons through authenticated Admin APIs.
- [x] Retain **2BR Q1(c)(ii)** as Partial or uncertain: animal-mediated seed dispersal is related to Topic 13 but not explicitly established by its published content. Do not force a confirmed link or invent textbook pages.
- [x] Verify 12 source checksums, 32 optimistic revisions, unchanged question/scoring/source content and all 32 unchanged current accuracy assessments. Protect Chemistry 1C and the four January 2023 Biology workspaces.
- [x] Rerun the guarded AI policy. **0/32 questions and 0/156 subparts AI-approved**: existing page associations lack exact question/scheme block links. Mapping alone is not full content approval. All scoring and Student-release restrictions remain intact.
- [x] Pass 41 focused local review/AI-policy/analysis/confidence tests. No paid API call, migration, deployment or restart.
- [ ] Add/verify exact paper and marking-scheme block associations before rerunning AI approval; review proposed/unassigned visuals independently. Preserve earlier source-conflict warnings and any human decisions.
- [ ] Resolve the seed-dispersal evidence gap and complete independent Admin/scoring/Student-release gates. Do not treat supported curriculum coverage as automatic-marking readiness.

See [the curriculum-mapping audit](../../../guidelines/pastpapers/igcse/reviews/2026-11-09-june-2025-biology-curriculum-mapping.md). This follow-up does not change the collection count: **16/44 source-compared, 28 remaining**.

## June 2025 exact-evidence follow-up — 2026-11-11

- [x] Deploy audited Admin proposals, original-PDF region previews, durable AI jobs and revision-protected application.
- [x] Source-check and link all June 2025 2BR, 1BR, 1B and 2B subparts: 32 questions, 156 subparts, 554 region associations. Preserve the uncertain 2BR seed-dispersal mapping and all unrelated content/scoring/report decisions.
- [x] Append current source-comparison assessments and rerun guarded AI approval: 150/156 subparts and 3/32 parent questions AI approved. Six subparts retain explicit source-conflict/answer-visual gates; parent visual gates remain independent.
- [x] Verify authenticated production read-back, private previews, unauthenticated 401, normal Admin browser display, encrypted-backup deployment and 57 focused backend regressions. No Student release or automatic scoring was enabled.
- [ ] Complete independent Admin visual adjudication and publisher-conflict handling before release. Remaining 28 preliminary papers still require source comparison in explicit batches.

See [acceptance evidence](../../../guidelines/pastpapers/igcse/reviews/2026-11-11-june-2025-exact-evidence-linking.md) and [completed implementation plan](../completed/TODO-AI-EXACT-EVIDENCE-LINKING.md).


## Next delivery — final formative review and release (18 November 2026 handoff)

The [formative learning feature](../completed/TODO-FORMATIVE-ASSESSMENT-AND-TOPIC-PRACTICE.md) is implemented. All 44 supplied Biology paper sets are already imported. June 2025 2BR is the accepted pilot with all 31 subparts current/released and all four workflow stages complete. Do not reimport the corpus or require scoring certificates to unlock approved learning content.

Recommended next order: **June 2025 standard 1B**, then **2B**, then **1BR**. Latest workflow inventory: 1B 10 questions/46 subparts, image checks complete for 3/10 questions; 2B 6/30, images 0/6; 1BR 10/49, images 0/10. These counts distinguish workflow completion from existing extraction accuracy; they do not mean extraction confidence is zero.

- [ ] Confirm the next paper/batch with the owner and continue one paper at a time through the existing authenticated developer-review APIs.
- [ ] Use intake standard 1.6.0 and its formative policy: exact paper/scheme/report evidence, reviewed crops/labels, marking instructions/caps, source adjudications, confidence/provenance and current curriculum mappings. Keep genuine low-confidence/source blockers explicit.
- [ ] Apply the established above-75% guarded AI approval policy and release eligible independent content for formative practice. Do not repeat completed source reviews merely to generate scoring certificates, and do not fabricate evidence or override withdrawals.
- [ ] Record per-paper Student availability and any genuine image/source exceptions requiring manual input. No paid backend source evaluations or formal-exam publication are implicit in this handoff; agree any paid budget separately.

## June 2025 standard 2B — final formative review (19 November 2026)

Owner selected standard **2B** next, ahead of the proposed 1B order. See the [source review and acceptance record](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-june-2025-biology-2b-formative-review.md).

- [x] Compare exact bound paper/scheme/report sources, verify three PDF checksums and eleven original crop checksums; preserve the completed 2BR pilot.
- [x] Review and assign visuals to relevant subparts; clean the Q1 photograph, preserve labels/axes/units/blank table cell and remove flattened visual debris.
- [x] Complete all 30 current curriculum findings and source comparisons; retain original source histories, topic ownership and 70-mark inventory.
- [x] Record scheme-precedence decisions for Q3(b)(ii), Q5(c), and the two-mark Q6(b)(i) allocation; carry additional guidance into the Tutor-facing rubric.
- [x] Represent calculation full/partial bands, any-N caps, double-helix combined credit and the protein-synthesis subgroup cap; pass 16 allocation checks with no paid calls.
- [x] Guarded AI approval: 30/30 subparts; 29/30 current enabled Tutor releases. Five of six aggregate questions are AI-approved.
- [x] Fix the significant-figures/diagram false positive locally; pass 15 regression/structured-marking tests and saved-visual checks for all six questions.
- [ ] After deployment is authorised, deploy the local visual-reference fix and rerun guarded approval/release for Q3; confirm 30/30 releases and all four workflow stages complete. Production currently blocks Q3(b)(i) and consequently shows only 24/30 at aggregate workflow steps 3/4. No further manual image review or paid assessment is required for this specific false positive.
- [x] Respect the no-deployment instruction; no formal-exam publication or changes to Biology 2BR. The separate Tutor-practice wording improvement also remains local.

## All supplied Biology 2B / 2BR papers — 19 November 2026

Owner expanded the batch to **every supplied Paper 2 set**: 22 papers, 141 questions and 692 subparts. See the [per-paper review summary and production links](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-biology-paper2-batch-review.md).

- [x] Inventory all supplied 2B/2BR sources and verify their source identities; preserve the accepted June 2025 2BR pilot and the completed June 2025 2B source work.
- [x] Prepare the other 20 papers through authenticated Admin APIs with optimistic revisions, native table/text comparison, targeted original-page exception checks, exact evidence associations and current publication-bound Biology curriculum findings.
- [x] Recover omitted scheme rows, retain official additional guidance in the Tutor-facing rubric, separate wrongly labelled rows, record allocation discrepancies and clarify the erroneous codon relationship in the January 2020 2BR report without altering the original PDFs.
- [x] Inspect the crop contact sheets and prepare four complete replacement candidates for clipped life-cycle, biomass, coppicing and experimental-treatment diagrams. Keep candidate approval separate from text confidence.
- [x] Improve local extraction for older skill-coded mark columns, inline MC answers and font-proven superscripts/subscripts. Pass 57 focused extraction/visual/marking regressions; keep these code changes local under the no-deployment instruction.
- [x] Verify final authenticated API readbacks: all 22 papers retain 70 marks, all 692 subparts have current source findings, 685 estimates exceed 75%, 498 subparts are AI-approved and three remain human-approved. Preserve the existing 60 current Tutor releases; no new releases were enabled. Record per-paper eligibility and remaining blockers in the summary.
- [ ] Complete Admin review of pending visual candidates/associations, missing approved drawing answers and the explicit low-confidence/source-identity exceptions listed in the report. This batch is targeted source preparation, not exhaustive human certification of every newly prepared answer.
- [ ] Resolve January 2020 2BR Q3(a)'s uncertain curriculum passage and November 2021 2B's imported Q1 `h(i)`/standalone `i` label before treating those identities/mappings as final.
- [ ] After the owner reviews, release eligible new content for Tutor practice. No new Student release, formal-exam publication, paid model call, code deployment, commit or push is part of this preparation batch. Existing June 2025 releases are preserved.

Paper 1 sets remain outside this expanded Paper 2 batch. Historical counts above describe their dated deliveries and should not be read as the current Paper 2 readiness inventory.

## All supplied Paper 2 sets — Step 2 completion (19 November 2026)

- [x] Process all 22 supplied Biology 2B/2BR papers sequentially, checking supplied diagrams/tables against original sources and approving complete crops and relevant subpart associations.
- [x] With explicit owner approval, commit/push/deploy backend `e01fd6a` to correct numerical-precision and student-answer-drawing false positives. Pass 97 targeted backend regressions and production release acceptance, without a migration or frontend rebuild.
- [x] Verify production Step 2 green for all 22 papers and all 141 questions; preserve the 692-subpart inventory, 70 marks per paper, wording/rubrics/mappings and existing Student releases. No new Student releases or paid model calls.
- [x] Record [per-paper links, visual changes, deployment evidence and next-stage exceptions](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-biology-paper2-step2-visual-review.md).
- [ ] Continue Step 3 paper by paper. No further owner review of supplied-image crops is needed first. Prepare separately labelled generated answer examples for January 2023 2B Q3(b)(ii), January 2021 2BR Q2(b)(ii) and November 2020 2B Q2(a)(ii); retain the source/wording/curriculum exceptions in the report. These are not missing question-image crops.

The earlier dated preparation counts remain historical. This completion covers Step 2 only; final approval/reassessment and new Tutor release remain separate work.

## Sequential Paper 2 Step 3 pass — started 19 November 2026

- [x] June 2025 standard 2B: all 30 subparts and six questions pass final guarded approval; source/rubric/mapping/visual data and existing releases preserved.
- [x] June 2025 regional 2BR: verify 31/31 complete; preserve prior human decisions and all existing releases.
- [x] November 2024 standard 2B: repair eleven missing exact paper/scheme citation groups; verify 29/29 subparts and six questions AI-approved.
- [x] June 2024 standard 2B: complete exact evidence links and verify 32/32 subparts and six questions AI-approved.
- [x] Process all remaining supplied Paper 2 sets sequentially through the final source/curriculum and guarded-approval pass. Repair 212 exact paper/scheme block citations, source label/metadata problems and the documented rubric/curriculum/footer issues; preserve human decisions and existing releases. No paid calls or Step 4 releases are included.
- [x] Verify 18/22 papers fully green at Step 3: 136 AI-approved questions, 684 AI-approved subparts and three preserved human-approved subparts; 687/692 subparts are Tutor-eligible. The five held parts remain unreviewed rather than receiving an unsupported confidence uplift.
- [x] Final authenticated baseline verification passed for all 22 papers after corrections: preserve original extraction history, exact source versions/evidence, 70-mark totals, reviewed visuals, human decisions and existing releases. The 32-case allocation check passed. Review pass completed 19 November 2026; the explicitly held subparts below remain ongoing.
- [x] Record the owner's 19 November 2026 clarifications for June 2024 2BR Q2(b)(ii) and Q3(b), update the derived rubrics and current final assessments, pass 11 allocation checks and guarded AI approval, and release both for Tutor practice. Verify 31/31 current releases and Steps 3/4 complete; original PDFs, sibling reviews and earlier release IDs unchanged. [Adjudication record](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-june-2024-biology-2br-owner-adjudication.md).
- [x] Add a supported, explicitly AI-generated worked-example preparation/review path for January 2023 2B Q3(b)(ii)'s genetic cross, January 2021 2BR Q2(b)(ii)'s labelled potometer and November 2020 2B Q2(a)(ii)'s qualitative clotting-time curve. Keep the original question grids unchanged; do not invent official Pearson diagrams or measured values.
- [ ] Harden prepared-source-analysis API validation/normalization so future clients cannot persist empty source-issue IDs. Existing affected records in this pass were repaired through append-only authenticated API records; no backend code deployment was included.
- [x] Complete the separate Step 4 release decision on 19 November 2026: 627 new releases, 687 total current Tutor-practice subparts; five owner-held items excluded. The earlier Step 3 pass preserved the original 60 releases before this separately authorised Step 4 work.

[Step 3 progress and exceptions](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-biology-paper2-step3-final-review.md).

## Sequential Paper 2 Step 4 Tutor release — started 19 November 2026

- [x] Prepare a revision-checked, authenticated per-subpart release pass with explicit exclusions for the five owner-held items, preservation of withdrawals, current source/coverage validation and read-back verification. No paid calls or formal-exam publication.
- [x] Fix release of genuine unlettered whole questions without inventing subpart labels. Commit/push/deploy `36b0f97`, update OpenAPI, pass 56 Tutor/workflow/whole-question tests and contract freshness. Production backend-only deployment/backup/schema/HTTPS acceptance passed; unrelated local work excluded.
- [x] Finish sequential release and authenticated verification on 19 November 2026: 627 new releases, 687 current Tutor-practice subparts, 18/22 papers fully released. Preserve the prior 60 release IDs, all source/review/approval data and formal-exam state. The five owner-held subparts remain excluded; their four papers are correctly partial. No paid model calls.

[Step 4 release record](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-biology-paper2-step4-tutor-release.md). The five held subparts remain separate from this release pass.


## Final Paper 2 drawing examples — completed 19 November 2026

Started and completed: 2026-11-19.

- [x] Add bounded, source-checked genetic-cross, labelled bubble-potometer and qualitative clotting-time worked examples; retain permanent AI-generated labels, accessible explanations, confidence and limitations.
- [x] Test, commit/push and deploy runtime `3842bd6` with encrypted backup, schema/HTTPS/route acceptance and no migration.
- [x] Through authenticated Admin APIs, approve/attach the three examples, retain exact original rubrics and question grids, refresh their source findings, resolve missing-answer issues and apply guarded AI approval.
- [x] Release January 2023 2B Q3(b)(ii), January 2021 2BR Q2(b)(ii) and November 2020 2B Q2(a)(ii), preserving previous releases and sibling reviews.
- [x] Verify all **22 Biology 2B/2BR papers**, **141 questions**, **692/692 Tutor-practice subparts** and all four workflow stages complete. No paid model calls or formal-exam publication.

[Completion record, production links and evidence](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-biology-paper2-worked-examples.md). Earlier dated counts remain historical. Paper 1 work and separate API hardening tasks remain ongoing.


## June 2025 Biology 1BR — four-step completion (19 November 2026)

Started and completed: 2026-11-19. Scope: this Paper 1 regional set only; previous Paper 2 releases remain intact.

- [x] Step 1: reconcile original source hashes, 10 questions, 49 exact scheme rows and 110 marks; preserve original extraction/evidence and represent official alternatives, maximum marks, calculation bands and combined responses. Pass 2,997 local allocation combinations.
- [x] Step 2: review selected source visuals and descriptions, correct both Q5 graph-caption crops, and approve/attach private AI-generated Q6 line-graph and Q9 PTC-cross examples. Preserve blank question grids, pedigree, source measurements and answer privacy.
- [x] Test/push/deploy bounded PTC renderer support (`4dbf854`) with encrypted backup, 34 worked-answer tests, frontend typecheck, current contracts and production acceptance; no migration.
- [x] Step 3: record current extraction-only findings and exact publication-bound curriculum evidence for all 49 parts; audit the scheme typo/report contradiction resolutions; guard AI approval above 75% for all 10 questions and 49 parts.
- [x] Step 4: release sequentially through authenticated revision-checked APIs; verify **49/49 current Tutor releases and all four labels complete**, source data/marks/history preserved, no formal-exam publication or paid model calls.
- [x] Verify the existing 22 Paper 2 sets retain all four steps complete and 692/692 current releases.

[Completion report, production links and evidence](../../../../guidelines/pastpapers/igcse/reviews/2026-11-19-june-2025-biology-1br-completion.md). Other Paper 1 sets and separate hardening tasks remain ongoing.


## June 2025 Biology 1B — four-step completion (20 November 2026)

Started: 2026-11-19. Completed: 2026-11-20. Scope: this standard Paper 1 set only.

- [x] Verify all three original PDF identities and reconcile 10 questions, 46 subparts and 110 marks with exact question/scheme evidence.
- [x] Preserve official alternatives, caps and partial-credit outcomes; explicitly adjudicate the Q4(b)(ii) three-versus-four publisher allocation discrepancy.
- [x] Review applicable source crops, retain complete labels/axes/tables, and reject three incomplete blood-diagram duplicates without deleting originals.
- [x] Inspect, approve and attach separate AI-labelled worked examples for the leaf starch-test result, Bb × Bb cross and paired line graph.
- [x] Record current final source and published-curriculum findings; verify all 10 questions/46 subparts are AI-approved.
- [x] Verify 46/46 current Tutor-practice releases and all four workflow steps complete. Formal-exam publication remains unchanged.
- [x] Verify original extraction/wording/marks/evidence/mappings are preserved and private answer previews reject unauthenticated requests. No paid model calls.

[Completion report](../../../../guidelines/pastpapers/igcse/reviews/2026-11-20-june-2025-biology-1b-completion.md). Remaining Paper 1 work continues sequentially with November 2024 1B; it is not complete.


## November 2024 Biology 1B — four-step completion (20 November 2026)

Started and completed: 2026-11-20.

- [x] Reconcile 10 questions, 45 subparts and 110 marks against three unchanged original PDFs; recover the question-number-only six-blank lungs scheme row.
- [x] Add exact question/scheme block references, preserving existing page links and original wording/marks/history.
- [x] Review source crops and replace incomplete dog-diagram assignments with the full labelled crop; retain rejected assets.
- [x] Inspect, approve and attach separate AI-labelled breathing-rate graph and fruit-fly cross examples.
- [x] Complete all 45 current published-curriculum mappings and final source findings; all questions/subparts AI-approved.
- [x] Verify 45/45 current Tutor-practice releases and all four steps green. Formal-exam publication unchanged; no paid calls.
- [x] Recheck private previews reject unauthenticated requests and previous 22 Paper 2 sets retain 692/692 current releases.

[Completion report](../../../../guidelines/pastpapers/igcse/reviews/2026-11-20-november-2024-biology-1b-completion.md). Remaining Paper 1 work continues with June 2024 standard 1B.


## June 2024 standard Biology 1B — four-step completion (20 November 2026)

Started and completed: 2026-11-20.

- [x] Reconcile 10 questions, 45 subparts and 110 marks; verify unchanged original source PDFs and extraction history.
- [x] Complete exact paper/scheme citations and official caps/partial-credit guidance; reconstruct the reviewed table layouts without changing source values or answer blanks.
- [x] Review all source visuals, retain complete arrows/labels/keys and reject incomplete duplicate fragments without deleting originals.
- [x] Inspect, approve and attach separate AI-labelled pondweed graph and CF carrier-cross examples.
- [x] Record current publication-bound curriculum findings and final source assessments; all 10 questions/45 parts AI-approved.
- [x] Verify 45/45 current Tutor-practice releases and all four steps complete, with formal-exam publication unchanged and no paid calls.

[Completion report](../../../../guidelines/pastpapers/igcse/reviews/2026-11-20-june-2024-biology-1b-completion.md). Continue sequentially with June 2024 regional 1BR; other Paper 1 sets remain ongoing.


## June 2024 regional Biology 1BR — four-step completion (20 November 2026)

Started and completed: 2026-11-20.

- [x] Reconcile 10 questions, 46 subparts and 110 marks; verify unchanged original source identities/history and exact source-block links.
- [x] Review complete crop labels/keys/pedigrees and the declared snail-table layout repair; retain rejected originals.
- [x] Inspect, approve and attach AI-labelled eight-observation snail graph and Dd × dd cross.
- [x] Fix the reusable graph-segment bound, pass 44 relevant tests/contracts/typecheck, deploy backend-only and verify production acceptance.
- [x] Audit and exclude the contradictory Q7(b)(ii) report caption using the original graph and official scheme.
- [x] Complete all 46 current published-curriculum/source findings and guarded AI approvals; verify 46/46 current Tutor-practice releases and four green steps.
- [x] Verify declared table-only prompt changes, preserved original extraction/marks and authenticated-only private answer previews. No paid calls; formal exam unchanged.

[Completion report](../../../../guidelines/pastpapers/igcse/reviews/2026-11-20-june-2024-biology-1br-completion.md). Continue with November 2023 standard 1B; remaining Paper 1 work is ongoing.


## November 2023 Biology 1B — four-step completion (20 November 2026)

Started and completed: 2026-11-20.

- [x] Reconcile 10 questions, 45 subparts and 110 marks; verify unchanged source identities, extraction history and all existing exact block citations.
- [x] Inspect and preserve approved source visual assignments and the official Q8(b)(i) scheme diagram unchanged.
- [x] Prepare, inspect, approve and attach separate AI-labelled nine-point breathing graph and guinea-pig cross examples.
- [x] Audit and exclude the reversed Q4(a) report comparison using the original diagram and scheme.
- [x] Complete 45 current publication-bound curriculum/source findings and guarded AI approvals.
- [x] Verify 45/45 current Tutor-practice releases, four green steps and private-preview authentication. Formal exam unchanged; no paid calls.

[Completion report](../../../../guidelines/pastpapers/igcse/reviews/2026-11-20-november-2023-biology-1b-completion.md). Continue with January 2023 standard 1B; other Paper 1 work remains ongoing.


### January 2023 standard 1B completion — 2026-11-20

- [x] Completed all four workflow steps for 10 questions / 47 subparts / 110 marks; 47 current Tutor-practice releases, formal exam unpublished.
- [x] Preserved reviewed source crops and official septum answer; added the reviewed, AI-labelled moth graph and current textbook mappings.
- [x] Audited four publisher discrepancies and verified 3,274 allocation combinations without paid model calls.
- [x] Verified source/history preservation, current decisions and private-preview authentication.
- Evidence: `guidelines/pastpapers/igcse/reviews/2026-11-20-january-2023-biology-1b-completion.md`.
- Next: January 2023 regional 1BR; remaining Paper 1 batch is ongoing.


### January 2023 regional 1BR completion — 2026-11-21

- [x] Completed all four steps for 11 questions / 45 assessed parts / 110 marks, including the seven-blank whole Q6 and Q11; 45 current Tutor-practice releases, formal exam unpublished.
- [x] Restored the source virus image with its P label; preserved other reviewed source visuals and recovered the exact Q7(c)(ii) scheme row.
- [x] Prepared and separately reviewed AI-labelled pyramid, paired ant graph and genetic cross; verified current textbook mappings and 3,047 allocation combinations without paid model calls.
- [x] Deployed tested bounded pyramid renderer b8ca484; 53 tests, contract/typecheck and production acceptance passed.
- [x] Verified all current releases, source/history preservation and private-preview authentication after the Q7 wording refinement.
- Evidence: `guidelines/pastpapers/igcse/reviews/2026-11-20-january-2023-biology-1br-completion.md`.
- Next: June 2022 standard 1B. Whole Paper 1 batch remains ongoing.


### June 2022 standard 1B completion — 2026-11-21

- [x] Completed all four steps: 10 questions / 43 parts / 110 marks; 43 current Tutor-practice releases, formal exam unpublished.
- [x] Backfilled the missing pending-review source inventory; corrected instruction-as-point and numeric extraction errors; bound 86 exact question/scheme evidence-link sets.
- [x] Reviewed all original crops, restored the complete labelled Q6 cell pair, and separately reviewed AI-labelled pyramid, rat cross and ten-point wheat graph.
- [x] Preserved conditional guidance and nested caps; checked 4,478 allocation combinations and current published-topic mappings without paid model calls.
- [x] Audited the Q7 report error and Q8 scheme introductory typo; verified saved rubrics, immutable extraction history and private-preview authentication.
- Evidence: `guidelines/pastpapers/igcse/reviews/2026-11-21-june-2022-biology-1b-completion.md`.
- Next: June 2022 regional 1BR. Whole Paper 1 batch remains ongoing.
