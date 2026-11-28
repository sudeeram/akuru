"""Synthetic/public native-layout fixtures; no licensed source PDFs in CI."""
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys,json
from types import SimpleNamespace as Row

import pymupdf
import pytest
from app.services.assessments import official_paper_duration

scripts=Path(__file__).resolve().parents[2]/'scripts'
spec=spec_from_file_location('pearson_intake',scripts/'pearson_intake.py');intake=module_from_spec(spec);spec.loader.exec_module(intake)
spec=spec_from_file_location('pearson_import',scripts/'import-pearson-intake.py');importer=module_from_spec(spec);spec.loader.exec_module(importer)


def line(text,x=60,y=100,page=2):return dict(text=text,x=x,y=y,page=page,box=[x,y,x+100,y+10])


def test_mark_allocation_does_not_terminate_mc_options_and_dots_do_not_create_parts():
    records=[line('(a) Which group?',y=100),line('(1)',x=490,y=115),
        line('A bacteria',x=130,y=140),line('B viruses',x=130,y=160),
        line('(b) Explain.',y=200),line('(2)',x=490,y=220)]
    stem,parts,issues=intake.split_parts(records)
    assert [p['label'] for p in parts]==['a','b']
    assert [p['marks'] for p in parts]==[1,2]
    assert 'B viruses' in parts[0]['extractionCandidate']
    assert not issues


def test_nested_context_is_kept_for_each_child_and_cross_page_minor_continues():
    records=[line('Shared stem'),line('(a) Use this table.',y=120),line('(i) Name one.',y=140),
        line('(1)',x=490,y=150),line('(ii) Explain why.',y=60,page=3),line('(2)',x=490,y=80,page=3)]
    stem,parts,issues=intake.split_parts(records)
    assert stem=='Shared stem'
    assert [p['label'] for p in parts]==['a(i)','a(ii)']
    assert all('Use this table.' in p['extractionCandidate'] for p in parts)
    assert parts[1]['sourcePages']==[3]


def test_page_furniture_and_dotted_answer_slots_are_excluded_but_units_remain():
    pdf=pymupdf.open();page=pdf.new_page()
    for point,text in [((60,100),'(a) Calculate 5 cm3.'),((490,120),'(2)'),((60,160),'1 ...................'),((60,790),'P123456A0128'),((10,200),'DO NOT WRITE IN THIS AREA')]:page.insert_text(point,text)
    records=intake.line_records(pdf)
    assert [r['text'] for r in records]==['(a) Calculate 5 cm3.','(2)']
    assert intake.clean_text(records)=='(a) Calculate 5 cm3.'


def pdf_file(path,cover):
    path.parent.mkdir(parents=True,exist_ok=True);pdf=pymupdf.open();p=pdf.new_page();p.insert_text((60,80),cover);pdf.save(path);pdf.close()


def test_catalogue_verifies_paperbr_from_content_and_quarantines_wrong_report(tmp_path):
    for kind,prefix,internal in [('Question-paper','Questionpaper','2BR'),('Mark-Scheme','Markscheme','2BR'),('Examiner-report','Examinerreport','2B')]:
        pdf_file(tmp_path/kind/f'{prefix}-PaperBR-January2020.pdf',f'Biology 4BI1 Paper {internal}')
    rows=intake.catalogue(tmp_path)
    assert all(r['component']=='2BR' for r in rows)
    assert 'internal_component_conflict_or_unreadable' in next(r for r in rows if r['kind']=='examinerReport')['issues']
    assert not any('internal_component_conflict_or_unreadable' in r['issues'] for r in rows if r['kind']!='examinerReport')
    assert next(r for r in rows if r['kind']=='markScheme')['path'].startswith('Mark-Scheme')


def test_catalogue_keeps_provisional_as_distinct_source(tmp_path):
    pdf_file(tmp_path/'Markscheme-Paper1B-June2021.pdf','Mark Scheme Results 4BI1 Paper 1B')
    pdf_file(tmp_path/'ProvisionalMarkscheme-Paper1B-June2021.pdf','Mark Scheme Provisional 4BI1 Paper 1B')
    rows=intake.catalogue(tmp_path)
    assert len(rows)==2 and sum(r['provisional'] for r in rows)==1
    assert len({r['sha256'] for r in rows})==2


@pytest.mark.parametrize('component,minutes',[('1B',120),('1BR',120),('2B',75),('2BR',75),('1C',120),('2CR',75)])
def test_biology_and_chemistry_official_timers(component,minutes):
    assert official_paper_duration(Row(component=component,source_metadata={}),1)==minutes


def test_unreviewed_scheme_transcription_cannot_enable_automatic_marking():
    q=dict(subparts=[dict(label='a',sourcePages=[2],schemePages=[4],schemeExtractionCandidate='Any two of four points')],source={'reportHeadingCandidatePdfPages':[5]},issues=[])
    live=dict(data=dict(parts=[dict(label='a',prompt='Explain the result.')]))
    pages={kind:[dict(pageNumber=n,renderAssetId='asset')] for kind,n in [('question',2),('markScheme',4),('examinerReport',5)]}
    data=importer.enrich_question(q,live,pages)
    part=data['parts'][0]
    assert part['assessmentReadiness']=='manual_only'
    assert part['examinerAdvice']==''
    assert 'Any two of four' in part['assessmentReadinessReason']
    assert part['schemeSources']==[dict(page=4,assetId='asset')]


def test_invalid_source_hash_blocks_before_authentication(tmp_path):
    out=tmp_path/'.akuru-intake';out.mkdir();(tmp_path/'x.pdf').write_bytes(b'wrong')
    bank=dict(status='local_draft_unreleased',studentAccess=False,papers=[dict(paperKey='test',files={'question':'x.pdf'},sourceSha256={'question':'0'*64})])
    (out/'4-test.json').write_text(json.dumps(bank))
    with pytest.raises(ValueError,match='hash'):importer.planned_banks(tmp_path)


def test_proposed_points_never_accept_mc_distractor_explanations():
    points=intake.proposed_points('C (protoctists)\nA is not the answer as bacteria lack nuclei\nB is not the answer')
    assert len(points)==1 and points[0]['text']=='C (protoctists)'
    assert points[0]['kind']=='other'


def test_bullet_transcription_preserves_alternatives_without_inventing_rules():
    points=intake.proposed_points('An explanation that makes reference to two points:\n• respiration / releases energy (1)\n• movement / swimming (1)')
    assert len(points)==2
    assert '/ releases energy' in points[0]['text']
    assert all('dependsOn'not in p for p in points)


def test_topic_hints_require_multiple_discriminative_source_terms():
    corpus=[dict(topicRef='cells',code='1',title='Cells',chunks=[{'text':'mitochondria respiration nucleus chromosomes organelles'}]),
        dict(topicRef='environment',code='2',title='Environment',chunks=[{'text':'pollution nitrates eutrophication oxygen algae'}])]
    assert importer.suggest_topics('The diagram shows results',corpus)==[]
    hints=importer.suggest_topics('Explain mitochondria respiration nucleus chromosomes',corpus)
    assert len(hints)==1 and hints[0][0]['topicRef']=='cells'


def test_candidate_description_uses_source_labels_without_claiming_approval():
    from app.services.paper_visual_layout import candidate_alt_text
    pdf=pymupdf.open();page=pdf.new_page();page.insert_text((80,100),'Volume of air in lungs')
    text=candidate_alt_text(page,'diagram',pymupdf.Rect(60,60,300,140),2)
    assert 'Volume of air in lungs' in text
    assert 'Check the full source page' in text
    assert 'PDF page 2' in text


def test_drawing_response_detection_does_not_confuse_drawing_a_conclusion():
    assert importer.drawing_required('Draw a labelled diagram of the cell.')
    assert importer.drawing_required('Plot the results on the grid.')
    assert not importer.drawing_required('Draw a conclusion from these results.')


def test_readback_reconciliation_ignores_only_server_added_source_links():
    expected={'prompt':'Question','parts':[{'prompt':'Explain','schemeSources':[{'page':4,'assetId':None}]}]}
    actual={'prompt':'Question','parts':[{'prompt':'Explain','schemeSources':[{'page':4,'blockId':'server-link'}]}]}
    assert importer.same_content(actual,expected)
    actual['parts'][0]['prompt']='Admin correction'
    assert not importer.same_content(actual,expected)
    actual['parts'][0]['prompt']='Explain'
    actual['parts'][0]['schemeSources'][0]['page']=5
    assert not importer.same_content(actual,expected)


def test_complete_build_handles_repeated_continuation_question_number(tmp_path):
    folder=tmp_path/'Question-paper';folder.mkdir()
    doc=pymupdf.open();p=doc.new_page();p.insert_text((60,80),'Biology 4BI1 Paper 1B')
    p=doc.new_page();p.insert_text((43,90),'1 Read this shared passage.')
    p=doc.new_page();p.insert_text((43,90),'1 (a) Explain the source evidence.');p.insert_text((490,120),'(110)');p.insert_text((300,300),'(Total for Question 1 = 110 marks)')
    doc.save(folder/'Questionpaper-Paper1B-June2025.pdf');doc.close()
    pdf_file(tmp_path/'Mark-scheme/Markscheme-Paper1B-June2025.pdf','Biology 4BI1 Paper 1B')
    bank=intake.build_bank(tmp_path,intake.catalogue(tmp_path))
    assert bank['papers'][0]['totalMarks']==110
    question=bank['questions'][0]
    assert question['sharedStemExtractionCandidate']=='Read this shared passage.'
    assert question['subparts'][0]['label']=='a'
    assert question['subparts'][0]['marks']==110
    assert '1 (a)'not in question['subparts'][0]['extractionCandidate']


def test_inconsistent_subpart_totals_block_intake():
    bank=dict(status='local_draft_unreleased',studentAccess=False,papers=[dict(paperKey='p',questionCount=1,totalMarks=2)],questions=[dict(paperKey='p',number='1',marks=2,subparts=[dict(label='a',marks=1)])])
    with pytest.raises(ValueError,match='subpart inventory'):intake.validate_bank(bank)


def test_get_transient_failure_retries_but_post_is_never_repeated(monkeypatch):
    from unittest.mock import Mock
    import urllib.error,io
    monkeypatch.setattr(importer.time,'sleep',lambda _:None)
    def failure():return urllib.error.HTTPError('https://example.test/api',502,'Bad gateway',{},io.BytesIO(b'{}'))
    client=importer.Client.__new__(importer.Client);client.origin='https://example.test';client.csrf='test';client.opener=Mock()
    client.opener.open.side_effect=[failure(),io.BytesIO(b'{"ok":true}')]
    assert client.call('documents')=={'ok':True}
    assert client.opener.open.call_count==2
    client.opener.open.reset_mock();client.opener.open.side_effect=[failure()]
    with pytest.raises(RuntimeError,match='502'):client.call('documents',{'write':True})
    assert client.opener.open.call_count==1


def test_private_checkpoint_replaces_existing_world_readable_file(tmp_path):
    import stat
    path=tmp_path/'receipt.json';path.write_text('{}');path.chmod(0o644)
    importer.save_private(path,{'status':'draft'})
    assert stat.S_IMODE(path.stat().st_mode)==0o600
    assert json.loads(path.read_text())=={'status':'draft'}


def test_existing_same_hash_with_wrong_session_is_not_adopted(tmp_path,monkeypatch):
    from unittest.mock import Mock
    import hashlib
    source=tmp_path/'source.pdf';source.write_bytes(b'%PDF fixture');sha=hashlib.sha256(source.read_bytes()).hexdigest()
    out=tmp_path/'.akuru-intake';out.mkdir()
    paper=dict(paperKey='4BI1-test',component='1B',year=2025,session='June',variant='standard',files={'question':'source.pdf'},sourceSha256={'question':sha})
    (out/'4-test.json').write_text(json.dumps(dict(status='local_draft_unreleased',studentAccess=False,subject='biology',course='igcse',provenance=[],papers=[paper],questions=[])))
    client=Mock();client.call.return_value={'documents':[dict(checksum=sha,removedAt=None,subjectId='biology',courseId='igcse',kind='past_paper',component='1B',year=2025,session='January',variant='standard')]}
    monkeypatch.setattr(importer,'Client',Mock(return_value=client))
    args=Row(source_root=tmp_path,paper_key=None,execute=True,origin='https://example.test',credentials=tmp_path/'unused.env',receipt=None)
    with pytest.raises(RuntimeError,match='different source identity'):importer.run(args)
    client.call.assert_called_once_with('documents')


def test_older_pdf_private_font_bullets_and_plain_mc_answers_are_extracted():
    points=intake.proposed_points('An explanation that makes reference to three points:\n\uf0b7 photosynthesis (1)\n\uf0b7 sunlight (1)\n\uf0b7 chloroplasts (1)')
    assert len(points)==3 and points[0]['text']=='photosynthesis (1)'
    points=intake.proposed_points('The only correct answer is\nA it is digested into amino acids\nB is not correct as bile does not digest protein')
    assert len(points)==1 and points[0]['text'].startswith('A it is digested')


def test_rich_seed_uses_only_bounded_private_draft_fields():
    question=dict(sharedStemExtractionCandidate='',issues=[],subparts=[dict(label='a',marks=1,sourcePages=[2],schemePages=[4],extractionCandidate='Name a cell.',schemeExtractionCandidate='Nucleus',proposedMarkingPoints=[dict(code='P1',text='Nucleus',kind='other')])],source={'reportHeadingCandidatePdfPages':[]})
    bank={'questions':[question]}
    importer.prepare_rich_seed(bank,None)
    assert bank['reviewProposalVersion']==1
    fields=question['subparts'][0]['reviewProposal']
    assert set(fields)=={'markingPoints','responseType','assessmentReadinessReason','coverageReason'}
    assert fields['markingPoints'][0]['text']=='Nucleus'
    assert 'status'not in fields and 'topicRefs'not in fields


def test_cover_misprint_override_requires_all_three_hashes_and_keeps_observed_cover():
    import copy
    rows=[dict(paperKey='p',subject='biology',kind=role,sha256=role,component='2BR',internalComponent='2B' if role=='examinerReport' else '2BR',issues=['internal_component_conflict_or_unreadable'] if role=='examinerReport' else []) for role in ['question','markScheme','examinerReport']]
    override=dict(paperKey='p',subject='biology',role='examinerReport',sourceSha256={r['kind']:r['sha256'] for r in rows},coverComponent='2B',verifiedComponent='2BR',review='review.md',reportPagesByQuestion={'6':[5,6]})
    wrong=copy.deepcopy(rows);wrong[0]['sha256']='new-source'
    intake.apply_identity_overrides(wrong,[override])
    assert 'internal_component_conflict_or_unreadable' in wrong[2]['issues']
    intake.apply_identity_overrides(rows,[override])
    assert rows[2]['internalComponent']=='2B' and rows[2]['verifiedComponent']=='2BR'
    assert 'internal_component_conflict_or_unreadable'not in rows[2]['issues']
    assert rows[2]['reportPagesByQuestion']=={'6':[5,6]}


def test_closed_connection_retries_reads_but_never_blindly_repeats_writes(monkeypatch):
    import http.client, io
    from unittest.mock import Mock
    monkeypatch.setattr(importer.time, 'sleep', lambda _: None)
    client = importer.Client.__new__(importer.Client)
    client.origin = 'https://example.test'; client.csrf = 'test'; client.opener = Mock()
    client.opener.open.side_effect = [http.client.RemoteDisconnected(), io.BytesIO(b'{"ok":true}')]
    assert client.call('documents') == {'ok': True}
    assert client.opener.open.call_count == 2
    client.opener.open.reset_mock()
    client.opener.open.side_effect = [http.client.RemoteDisconnected()]
    with pytest.raises(http.client.RemoteDisconnected):
        client.call('documents', {'write': True})
    assert client.opener.open.call_count == 1


def test_marking_point_split_keeps_decimal_values_and_omits_description_heading():
    points = intake.proposed_points("A description that includes\n1. 0.683 × 100 = 68.3 (2)\n2. 67.9 or 68 (2)")
    assert len(points) == 2
    assert points[0]['text'] == '0.683 × 100 = 68.3 (2)'
    assert points[1]['text'] == '67.9 or 68 (2)'


def test_report_headings_without_space_keep_image_only_continuations_and_stop_summary():
    import pymupdf
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((70, 70), 'Question3(b)ii')
        pdf.new_page()  # candidate image with no native text
        pdf.new_page().insert_text((70, 70), 'This example earned two marks.')
        pdf.new_page().insert_text((70, 70), 'Question 4(a)')
        pdf.new_page().insert_text((70, 70), 'Paper Summary')
        sections = intake.report_sections(pdf)
        assert sections[3][0]['pages'] == [1, 2, 3]
        assert sections[4][0]['pages'] == [4]


def test_gap_fill_continuation_words_after_leading_dots_are_not_answer_furniture():
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        page.insert_text((60,100), '.................. level.')
        page.insert_text((60,130), '.................. or movement. Some remains.')
        page.insert_text((60,160), '1 ..................')
        lines=intake.line_records(pdf)
        assert [r['text'] for r in lines] == ['.................. level.', '.................. or movement. Some remains.']


def test_report_two_question_headings_on_one_page_keep_both_associations():
    import pymupdf
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        page.insert_text((70,70), 'Question 1(a)')
        page.insert_text((70,150), 'Question 2(b)ii')
        sections=intake.report_sections(pdf)
        assert sections[1][0]['pages'] == [1]
        assert sections[2][0]['pages'] == [1]


@pytest.mark.parametrize('mark', ['2', '2\ncomp', '2\nexp', '2 grad'])
def test_scheme_skill_code_does_not_hide_answer_and_guidance_columns(monkeypatch, mark):
    monkeypatch.setattr(intake, 'line_records', lambda pdf: [line('1(a)', page=1), line('Two source criteria', x=150, y=120, page=1)])
    table = Row(extract=lambda: [['1(a)', 'Two source criteria', 'Accept equivalent wording', mark]])
    page = Row(find_tables=lambda: Row(tables=[table]), get_text=lambda mode: {'blocks': []})
    entries = intake.scheme_entries([page])[(1, 'a')]
    assert entries[0]['answerCells'] == ['Two source criteria']
    assert entries[0]['guidanceCells'] == ['Accept equivalent wording']


@pytest.mark.parametrize('source, expected', [
    ('The only correct answer is C 7.5\nA is not correct as it is not 2.5', 'C 7.5'),
    ('The only correct answer is D\nA is not correct as it can divide', 'D'),
    ('The only correct answer is\nB (quadrat)\nC is incorrect', 'B (quadrat)'),
])
def test_inline_official_mc_answer_is_not_lost(source, expected):
    assert [p['text'] for p in intake.proposed_points(source)] == [expected]


def test_native_notation_uses_font_positions_without_guessing_integer_values():
    spans = [dict(text='1.8 x 10', size=10, flags=0, origin=(10,30)), dict(text='13', size=6, flags=1, origin=(45,26)), dict(text=' (3)', size=10, flags=0, origin=(50,30))]
    assert intake.notation_line({'spans':spans}) == '1.8 x 10¹³ (3)'
    spans = [dict(text='H', size=10, flags=0, origin=(10,30)), dict(text='2', size=6, flags=0, origin=(17,33)), dict(text='O', size=10, flags=0, origin=(22,30))]
    assert intake.notation_line({'spans':spans}) == 'H₂O'
    assert intake.notation_line({'spans':[dict(text='1013',size=10,flags=0,origin=(10,30))]}) == '1013'


def test_table_notation_restoration_stays_bound_to_an_actual_source_line():
    line = {'spans':[dict(text='Rate / cm',size=10,flags=0,origin=(10,30)),dict(text='3',size=6,flags=1,origin=(60,26))]}
    page = Row(get_text=lambda mode: {'blocks':[{'type':0,'lines':[line]}]})
    assert intake.restore_native_notation(page,'Rate / cm3\n1013') == 'Rate / cm³\n1013'
    assert intake.restore_native_notation(page,'Rate / cm30') == 'Rate / cm30'


def test_table_notation_restoration_tolerates_font_run_padding():
    line = {'spans':[dict(text='2.53 x 10',size=10,flags=0,origin=(10,30)),dict(text='14 ',size=6,flags=1,origin=(60,26)),dict(text=' (2)  ',size=10,flags=0,origin=(70,30))]}
    page = Row(get_text=lambda mode: {'blocks':[{'type':0,'lines':[line]}]})
    assert intake.restore_native_notation(page,'2.53 x 1014 (2)\n1014') == '2.53 x 10¹⁴ (2)\n1014'


def test_native_question_table_binds_to_subpart_and_keeps_blank_cells():
    import pymupdf

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((55, 100), "(a) Complete the table.")
        for x in (103, 280, 450):
            page.draw_line((x, 123), (x, 205))
        for y in (123, 150, 177, 205):
            page.draw_line((103, y), (450, y))
        page.insert_text((110, 144), "Role")
        page.insert_text((290, 144), "Substance")
        page.insert_text((110, 169), "Example")
        page.insert_text((290, 169), "Water")
        page.insert_text((110, 198), "Digests fat")
        page.insert_text((63, 224), "Give one further example.")
        page.insert_text((452, 250), "(2)")
        records = intake.line_records(pdf)
        table_candidates = intake.question_page_tables(pdf, records)
        stem, parts, issues = intake.split_parts(records)
        assert intake.attach_question_tables(records, stem, parts, table_candidates, issues) == []
        table, = parts[0]['contentTables']
        assert table['headers'] == ['Role', 'Substance']
        assert table['rows'] == [['Example', 'Water'], ['Digests fat', '']]
        assert 'Give one further example.' not in table['sourceText']
        assert table['status'] == 'proposed'
