import pytest

from app.errors import DomainError
from app.schemas.official_paper_reviews import QuestionTable, ReviewEvidence, ReviewQuestionData
from app.services.question_tables import render, seed, validate


def table(**changes):
    return dict(page=3, bounds=dict(x0=.1, y0=.1, x1=.7, y1=.5),
                sourceText='Role\nSubstance\nExample\nWater\nDigests fat',
                headers=['Role', 'Substance'], rows=[['Example', 'Water'], ['Digests fat', '']],
                status='approved') | changes


def test_reviewed_table_replaces_exact_span_and_preserves_prose_and_blanks():
    reviewed = QuestionTable.model_validate(table())
    raw = 'Water is one example.\n' + reviewed.sourceText + '\nGive one further example.'
    validate(raw, [reviewed], [ReviewEvidence(page=3)], require_approved=True)
    assert render(raw, [reviewed]) == (
        'Water is one example.\n| Role | Substance |\n| Example | Water |\n| Digests fat |  |\nGive one further example.'
    )
    assert render(raw, [reviewed.model_copy(update={'status': 'proposed'})]) == raw


def test_import_cannot_approve_tables_or_change_legacy_hash_fields():
    proposed = QuestionTable.model_validate(seed([table()])[0])
    assert proposed.status == 'proposed'
    with pytest.raises(DomainError, match='question_table_review_required'):
        validate(proposed.sourceText, [proposed], [ReviewEvidence(page=3)], require_approved=True)
    data = ReviewQuestionData(marks=1, parts=[dict(label='a', marks=1)])
    assert 'sharedTables' not in data.model_dump()
    assert 'contentTables' not in data.model_dump()['parts'][0]


def test_table_anchors_and_source_pages_fail_closed():
    reviewed = QuestionTable.model_validate(table())
    with pytest.raises(DomainError, match='invalid_table_source'):
        validate(reviewed.sourceText, [reviewed], [ReviewEvidence(page=2)], require_approved=True)
    with pytest.raises(DomainError, match='question_table_anchor_changed'):
        validate(f'{reviewed.sourceText}\n{reviewed.sourceText}', [reviewed], [ReviewEvidence(page=3)])
