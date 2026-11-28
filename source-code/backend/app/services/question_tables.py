"""Structured question tables and compatibility rendering for frozen publications."""
import re

from app.errors import DomainError


def seed(tables):
    # Native/imported content can only propose a table. Admin confirms fidelity.
    if not isinstance(tables, list) or any(not isinstance(table, dict) for table in tables):
        raise DomainError('invalid_question_tables', 'Provide an array of question table objects.', 422)
    from pydantic import ValidationError
    from app.schemas.official_paper_reviews import QuestionTable
    if len(tables) > 20:
        raise DomainError('invalid_question_tables', 'Too many tables in this question scope.', 422)
    try:
        return [QuestionTable.model_validate({**table, 'status': 'proposed'}).model_dump() for table in tables]
    except ValidationError as error:
        raise DomainError('invalid_question_tables', 'Check the bounds and rectangular cells of each proposed table.', 422) from error


def _anchors(text, source_text):
    return list(re.finditer(r'(?m)^' + re.escape(source_text) + r'$', text))


def validate(text, tables, sources, *, require_approved=False):
    pages = {source.page for source in sources}
    positions = []
    for table in tables:
        if table.page not in pages:
            raise DomainError('invalid_table_source', 'Link this table’s original PDF page in the same question scope.', 422)
        if require_approved and table.status != 'approved':
            raise DomainError('question_table_review_required', 'Review each proposed question table before approving the content.', 409)
        if table.status != 'approved':
            continue
        matches = _anchors(text, table.sourceText)
        if len(matches) != 1:
            raise DomainError('question_table_anchor_changed', 'Keep the original table transcription uniquely anchored in the wording.', 409)
        positions.append(matches[0].span())
    positions.sort()
    if any(first[1] > second[0] for first, second in zip(positions, positions[1:])):
        raise DomainError('question_table_overlap', 'Reviewed table blocks must occupy separate source regions.', 409)


def review_issues(data):
    shared = data.get('sharedTables', [])
    issues = ['Review the proposed table in the shared stem.'] if any(t['status'] != 'approved' for t in shared) else []
    issues.extend(f"Part {part['label'] or '(whole question)'}: review the proposed table."
                  for part in data['parts'] if any(t['status'] != 'approved' for t in part.get('contentTables', [])))
    return issues


def render(text, tables, *, require_match=False):
    """Serialize reviewed rows once for established question/AI text consumers."""
    replacements = []
    seen = set()
    for table in tables:
        if table.status != 'approved' or table.sourceText in seen:
            continue
        seen.add(table.sourceText)
        matches = _anchors(text, table.sourceText)
        if len(matches) != 1:
            if require_match:
                raise DomainError('question_table_anchor_changed', 'Retain the source table transcription once in the full question wording.', 409)
            continue
        lines = [table.headers, *table.rows]
        formatted = '\n'.join('| ' + ' | '.join(' '.join(cell.split()) for cell in row) + ' |' for row in lines)
        start, end = matches[0].span()
        replacements.append((start, end, formatted))
    for start, end, formatted in sorted(replacements, reverse=True):
        text = text[:start] + formatted + text[end:]
    return text


def matches_crop(table, page, kind, bounds):
    return (kind == 'table' and table['page'] == page and
            all(key in bounds and abs(bounds[key] - table['bounds'][key]) <= .018
                for key in ('x0', 'y0', 'x1', 'y1')))


def public_visuals(db, asset_ids, tables):
    from app.models import DocumentAsset

    approved = [table.model_dump() for table in tables if table.status == 'approved']
    if not approved:
        return asset_ids
    visible = []
    for asset_id in asset_ids:
        asset = db.get(DocumentAsset, asset_id)
        if asset is None or not any(matches_crop(table, asset.page_number, asset.asset_metadata.get('kind'),
                asset.asset_metadata.get('normalizedBounds', {})) for table in approved):
            visible.append(asset_id)
    return visible
