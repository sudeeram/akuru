#!/usr/bin/env python3
"""Preview structured table corrections for one existing paper. No model calls or review writes."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import uuid
from pathlib import Path

import pymupdf

from pearson_intake import line_records, question_page_tables

spec = importlib.util.spec_from_file_location('private_intake', Path(__file__).with_name('import-pearson-intake.py'))
intake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intake)


def load(path):
    return json.loads(path.read_text())


def fetch_paper(client, paper):
    questions = []
    offset = 0
    while True:
        payload = client.call(f'admin/official-paper-reviews/{paper}/review-package?offset={offset}&limit=20')
        if offset == 0:
            first = payload
        elif payload['sources'] != first['sources'] or payload['total'] != first['total']:
            raise ValueError('The source or question inventory changed during export. Export again.')
        rows = payload['questions']
        questions.extend(rows)
        offset += len(rows)
        if offset >= payload['total']:
            break
        if not rows:
            raise ValueError('Incomplete review export')
    return {**first, 'questions': questions}


def scopes(review):
    for item in review['questions']:
        question = item['question']
        data = question['data']
        if question['status'] == 'excluded':
            continue
        yield question['number'], None, data['sharedStem'], data['paperSources'], data.get('sharedTables', [])
        for part in data['parts']:
            if part['status'] != 'excluded':
                yield question['number'], part['label'], part['prompt'], part['paperSources'], part.get('contentTables', [])


def plan(review, pdf_bytes):
    source = next(item for item in review['sources'] if item['role'] == 'paper')
    if hashlib.sha256(pdf_bytes).hexdigest() != source['sha256']:
        raise ValueError('The PDF does not match the exact bound paper SHA-256.')
    if len(review['questions']) != review['total']:
        raise ValueError('Export the entire paper so competing owners can be detected.')
    candidates = []
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
        proposals = question_page_tables(pdf, line_records(pdf))
    by_scope = list(scopes(review))
    for page, matches in sorted(proposals.items()):
        page_scopes = [item for item in by_scope if page in {link['page'] for link in item[3]}]
        for position, (_, table) in enumerate(matches, 1):
            candidate = {'id': f'{page}:{position}', 'page': page}
            if not table:
                candidates.append({**candidate, 'state': 'manual', 'reason': 'Complex or unverified layout. Compare the original crop.'})
                continue
            # Allow PDF line wrapping to differ from the saved review while
            # requiring a complete, contiguous run starting and ending on lines.
            words = table['sourceText'].split()
            pattern = re.compile(r'(?m)^' + r'\s+'.join(map(re.escape, words)) + '$')
            owners = []
            for number, label, wording, _sources, existing in page_scopes:
                for match in pattern.finditer(wording):
                    owners.append((number, label, match.group(), existing))
            if len(owners) != 1:
                candidates.append({**candidate, 'state': 'manual',
                    'reason': 'No unique complete table span in the saved wording.',
                    'possibleOwners': [{'question': owner[0], 'part': owner[1]} for owner in owners],
                    'table': table})
                continue
            number, label, anchor, existing = owners[0]
            same_region = next((item for item in existing
                if item['page'] == page and all(abs(item['bounds'][key] - table['bounds'][key]) <= .018
                                               for key in table['bounds'])), None)
            state = 'already_recorded' if same_region else 'candidate'
            candidates.append({**candidate, 'state': state, 'number': number, 'partLabel': label,
                               'table': {**table, 'sourceText': anchor}})
    return {'schema': 1, 'paperId': review['paperId'], 'sources': review['sources'],
            'questions': review['questions'], 'candidates': candidates}


def prepare(manifest, number, decision, *, reopen=False):
    sha = next(source['sha256'] for source in manifest['sources'] if source['role'] == 'paper')
    if (decision.get('paperId') != manifest['paperId'] or decision.get('number') != number
            or decision.get('paperSha256') != sha):
        raise ValueError('The operator decision must identify this exact paper and question.')
    requested = decision.get('approveTableIds', [])
    if not requested or len(requested) != len(set(requested)):
        raise ValueError('Explicitly confirm one or more unique candidate IDs after comparing them with the PDF.')
    choices = [item for item in manifest['candidates']
               if item['id'] in requested and item.get('number') == number and item['state'] == 'candidate']
    if len(choices) != len(requested):
        raise ValueError('Only unrecorded, unambiguous candidates from this question can be prepared.')
    item, = [item for item in manifest['questions'] if item['question']['number'] == number]
    question = item['question']
    data = question['data']
    if (decision.get('reviewRevision') != question['revision']
            or decision.get('analysisContentHash') != question.get('analysisContentHash')):
        raise ValueError('The operator decision is for a different saved review baseline.')
    if not question.get('analysisContentHash'):
        raise ValueError('This question has no saved content baseline. Complete its source review first.')
    selected = {}
    for choice in choices:
        selected.setdefault(choice['partLabel'], []).append({**choice['table'], 'status': 'approved'})
    shared = selected.get(None)
    applicable = data['parts'] if shared else [part for part in data['parts'] if part['label'] in selected]
    findings = decision.get('sourceFindings', {})
    if set(findings) != {part['label'] for part in applicable}:
        raise ValueError('Provide a new exact source comparison for every affected part; shared tables affect all parts.')
    corrections = []
    for part in applicable:
        label = part['label']
        finding = findings[label]
        if finding.get('label') != label:
            raise ValueError('The source finding must identify the affected part.')
        paper_check = next((check for check in finding.get('sourceChecks', []) if check.get('role') == 'paper'), {})
        required_pages = {table['page'] for table in [*(shared or []), *selected.get(label, [])]}
        if paper_check.get('status') != 'checked' or not required_pages <= set(paper_check.get('pages', [])):
            raise ValueError('The source comparison must cover every affected table PDF page.')
        if part['status'] in ('approved', 'ai_approved') and not reopen:
            raise ValueError('Existing approval requires explicit --reopen-approved after checking release impact.')
        fields = {'contentTables': [*part.get('contentTables', []), *selected[label]]} if label in selected else {}
        corrections.append({'partLabel': label, 'expectedScopeHash': item['scopes'][label],
                            'fields': fields, 'sourceFinding': finding})
    provenance = decision.get('provenance')
    if not isinstance(provenance, list) or {entry.get('role') for entry in provenance} != {'paper', 'scheme', 'report'}:
        raise ValueError('Record source-specific reviewer provenance without inventing a model or confidence.')
    reason = decision.get('reason', '')
    if not isinstance(reason, str) or len(reason.strip()) < 10:
        raise ValueError('Give a source-bound reason for the correction.')
    key = uuid.uuid5(uuid.UUID(manifest['paperId']), json.dumps(
        [number, question['revision'], question['analysisContentHash'], decision, shared, corrections, reopen], sort_keys=True))
    return {'requestId': str(key), 'number': number,
            'expectedRevision': question['revision'], 'expectedAnalysisVersion': question['analysisVersion'],
            'expectedContentHash': question['analysisContentHash'], 'reason': reason, 'provenance': provenance,
            'corrections': corrections, 'reopenApproved': reopen,
            'sharedFields': {'sharedTables': [*data.get('sharedTables', []), *shared]} if shared else {}}



def verify(review, prepared):
    matches = [item['question'] for item in review['questions']
               if item['question']['number'] == prepared['number']]
    if len(matches) != 1 or matches[0]['revision'] <= prepared['expectedRevision']:
        raise ValueError('The expected question revision has not been applied.')
    question = matches[0]
    data = question['data']
    shared = prepared['sharedFields'].get('sharedTables')
    if shared is not None and data.get('sharedTables') != shared:
        raise ValueError('The saved shared tables differ from the prepared change.')
    parts = {part['label']: part for part in data['parts']}
    for correction in prepared['corrections']:
        label = correction['partLabel']
        tables = correction['fields'].get('contentTables')
        if tables is not None and parts[label].get('contentTables') != tables:
            raise ValueError(f'The saved tables for part {label} differ from the prepared change.')
    return {'number': question['number'], 'revision': question['revision'], 'status': question['status'],
            'partStatuses': {label: part['status'] for label, part in parts.items()}, 'tablesMatch': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['plan', 'prepare', 'verify'])
    parser.add_argument('--paper', required=True, type=uuid.UUID)
    parser.add_argument('--pdf', type=Path)
    parser.add_argument('--export', type=Path)
    parser.add_argument('--credentials', type=Path)
    parser.add_argument('--base-url', default='https://akuru.magicalinternational.com')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--decision', type=Path)
    parser.add_argument('--number')
    parser.add_argument('--reopen-approved', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    paper = str(args.paper)
    if args.command == 'plan':
        if not args.pdf or bool(args.export) == bool(args.credentials):
            parser.error('plan needs --pdf and exactly one of --export or --credentials')
        if args.export:
            review = load(args.export)
        else:
            client = intake.Client(args.base_url, args.credentials)
            try:
                review = fetch_paper(client, paper)
            finally:
                try:
                    client.call('auth/logout', {})
                except (ValueError, RuntimeError):
                    pass
        if review['paperId'] != paper:
            parser.error('The review export is for a different paper.')
        output = plan(review, args.pdf.read_bytes())
        states = {state: sum(item['state'] == state for item in output['candidates'])
                  for state in ('candidate', 'manual', 'already_recorded')}
        print(json.dumps(states))
    elif args.command == 'verify':
        if not args.export or not args.decision:
            parser.error('verify needs a fresh --export and the prepared stage payload in --decision')
        review = load(args.export)
        if review['paperId'] != paper:
            parser.error('The review export is for a different paper.')
        output = verify(review, load(args.decision))
        print(json.dumps(output))
    else:
        if not all([args.manifest, args.decision, args.number]):
            parser.error('prepare needs --manifest, --decision and --number')
        manifest = load(args.manifest)
        if manifest['paperId'] != paper:
            parser.error('The manifest is for a different paper.')
        output = prepare(manifest, args.number, load(args.decision), reopen=args.reopen_approved)
        print(f"Prepared question {args.number} for review; change-set ID {output['requestId']}.")
    intake.save_private(args.output, output)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
