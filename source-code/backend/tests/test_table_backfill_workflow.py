import importlib.util
from pathlib import Path

import pytest


def test_prepare_and_verify_single_question_with_revision_guard(monkeypatch):
    scripts = Path(__file__).resolve().parents[2] / 'scripts'
    monkeypatch.syspath_prepend(str(scripts))
    spec = importlib.util.spec_from_file_location('table_backfill', scripts / 'backfill-question-tables.py')
    workflow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workflow)

    paper = 'c197df40-f238-46db-927e-51d1cdbdb4e4'
    table = {'page': 3, 'sourceText': 'Name\nValue', 'status': 'proposed'}
    part = {'label': 'c', 'status': 'ai_approved'}
    question = {'number': '1', 'revision': 4, 'analysisVersion': 3,
                'analysisContentHash': 'a' * 64, 'status': 'ai_approved',
                'data': {'parts': [part]}}
    manifest = {'paperId': paper, 'sources': [{'role': 'paper', 'sha256': 'b' * 64}],
                'questions': [{'question': question, 'scopes': {'c': 'c' * 64}}],
                'candidates': [{'id': '3:1', 'number': '1', 'partLabel': 'c', 'state': 'candidate', 'table': table}]}
    decision = {'paperId': paper, 'paperSha256': 'b' * 64, 'number': '1',
                'reviewRevision': 4, 'analysisContentHash': 'a' * 64, 'approveTableIds': ['3:1'],
                'reason': 'Table checked against both source columns.',
                'sourceFindings': {'c': {'label': 'c', 'sourceChecks': [
                    {'role': 'paper', 'status': 'checked', 'pages': [3]}]}},
                'provenance': [{'role': role, 'method': 'manual'} for role in ('paper', 'scheme', 'report')]}
    with pytest.raises(ValueError, match='explicit'):
        workflow.prepare(manifest, '1', decision)
    with pytest.raises(ValueError, match='baseline'):
        workflow.prepare(manifest, '1', {**decision, 'reviewRevision': 1}, reopen=True)
    prepared = workflow.prepare(manifest, '1', decision, reopen=True)
    assert prepared == workflow.prepare(manifest, '1', decision, reopen=True)
    assert prepared['expectedRevision'] == 4
    with pytest.raises(ValueError, match='has not been applied'):
        workflow.verify(manifest, prepared)
    question['revision'] = 5
    part['contentTables'] = prepared['corrections'][0]['fields']['contentTables']
    assert workflow.verify(manifest, prepared)['tablesMatch']
