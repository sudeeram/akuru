# Existing past-paper table backfill

Use this workflow for a single paper already imported into AKURU. The planner reads the saved Admin review and the original PDF. It proposes a table only when the exact bound PDF hash matches and the complete table transcription has a unique location in one question scope. Complex grids, missing transcription, and ambiguous ownership require manual review. An existing table in the same source region is skipped.

The planner writes a private manifest. Source PDFs, manifests, source findings and credentials belong in ignored local storage. Changes to question content require a separate, explicit apply operation. Deploy the structured table fields and rendering before applying a production correction.

## 1. Plan and review one paper

From `source-code`, set `PAPER` to the paper's document UUID and `PDF` to its exact local source PDF. Use the normal Admin credentials file.

```sh
backend/.venv/bin/python scripts/backfill-question-tables.py plan \
  --paper "$PAPER" --pdf "$PDF" --credentials ../tmp/akuru-admin.env \
  --output ../tmp/table-plan.json
```

Use `--export` instead of `--credentials` for a saved full-paper review export. A partial export cannot prove unique ownership. Inspect each candidate in the manifest against the listed page and rectangle in the original PDF. Check the headers, units, row order, blank cells, and the question or subpart. Keep ambiguous entries unchanged unless a separate source review resolves them. Prefer the existing crop workflow for a complex layout.

## 2. Prepare one question correction

Create a private decision JSON with the following fields.

| Field | Value |
| --- | --- |
| `paperId`, `paperSha256`, `number` | Exact manifest paper and source hash, and the question number |
| `reviewRevision`, `analysisContentHash` | The selected question's saved revision and content hash |
| `approveTableIds` | Candidate IDs the reviewer checked against the original |
| `reason` | What was checked and why the table should replace the flattened presentation |
| `sourceFindings` | One current `PartAccuracy` object keyed by each affected part label. Use an empty key for a whole-question part. A shared table needs a finding for every sibling because it changes their shared context. |
| `provenance` | Actual paper, scheme and report provenance. Record manual checking as `manual`. Use previously recorded source findings only where still applicable and make clear which material was rechecked. |

The script starts with the exact table found by the deterministic planner and does not choose a confidence value. If wording, units, or data need substantive correction, use a regular prepared review with new source evidence.

```sh
backend/.venv/bin/python scripts/backfill-question-tables.py prepare \
  --paper "$PAPER" --number "$QUESTION" --manifest ../tmp/table-plan.json \
  --decision ../tmp/table-decision.json --output ../tmp/table-stage.json
```

Add `--reopen-approved` only after reviewing the impact on current Tutor releases for the affected question. A changed scope can lose its current approval or release eligibility pending the usual approval checks. Unchanged sibling scopes can carry forward from their existing assessments. Formal exam publication requires its own action.

## 3. Stage, inspect, apply and verify

Use [the prepared review CLI](15-prepared-past-paper-reviews.md) with the new stage payload. Stage with `developer-review.py stage`, get the change-set ID from the receipt, then use `preview` to inspect the exact changes, affected scopes, and release or scoring impact. Review one question at a time.

For `apply`, supply the exact preview hash and a unique request ID in the apply JSON. Set `evaluateApproval` and `releaseTutor` to `false` for this content correction. If the review revision, source or evidence changed, re-export and repeat the comparison. For an interrupted write, check the existing receipt and replay the same request ID and payload. Do not regenerate the ID to bypass a conflict. The API records revision, analysis and scope changes without a model inference call.

Export the changed question again using `developer-review.py export --number "$QUESTION"`. Then compare the saved table with the prepared payload.

```sh
backend/.venv/bin/python scripts/backfill-question-tables.py verify \
  --paper "$PAPER" --export ../tmp/table-readback.json \
  --decision ../tmp/table-stage.json --output ../tmp/table-verified.json
```

Review the updated source and Tutor release readiness. Reapprove or release the affected parts through the existing gates as appropriate, then verify the table renders once in Practice. Re-publishing a formal paper is a separate decision. A read-only plan is safe to rerun to track completed candidates.
