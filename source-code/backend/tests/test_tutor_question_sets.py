import copy
import json
import uuid
import pytest
from sqlalchemy import select
from app.ai.base import AIResult, AIUsage
from app.errors import DomainError
from app.models import OfficialPaperReviewQuestion, TutorQuestionSet, TutorPaperRelease
from app.services import tutor_question_sets as sets
from test_auth_integration import auth_client  # noqa: F401
from test_tutor_past_papers import _ready, _login_student


@pytest.mark.parametrize('message,kind,count',[
    ('Give me 5 questions from Coordination','official',5),
    ('Can you generate new questions from Topic 6?','generated',1),
    ('Generate three difficult questions from Topic 6','generated',3),
    ('Give me 20 past-paper questions from Topic 1','official',20)])
def test_count_intent(message,kind,count):
    assert sets.request_spec(message)['kind']==kind
    assert sets.request_spec(message)['count']==count


def test_limits_and_teaching():
    with pytest.raises(DomainError):sets.request_spec('Give me 100 questions from Topic 1')
    assert sets.request_spec('What is a cell?') is None
    assert sets.request_spec('Can you ask me a question from igcse chemistry paper?') is None


def begin(auth_client,monkeypatch,manual=False, *, student_headers=None):
    client,headers,db,root,child,topic,paper,scheme,settings=_ready(auth_client,monkeypatch)
    if manual:
        q=db.scalar(select(OfficialPaperReviewQuestion));data=copy.deepcopy(q.review_data)
        data['parts'][0]['assessmentReadiness']='manual_only';data['parts'][0]['assessmentReadinessReason']='Semantic answer.'
        q.review_data=data;db.commit()
    r=client.post(root+'/questions/1/chat-release',headers=headers,json={'partLabel':'a','revision':1,'confirmSelfContained':True})
    assert r.status_code==200,r.text
    sh,ref=_login_student(client,child,topic)
    if student_headers is not None:
        student_headers.update(sh)
    def send(message,key=None, guided_ref=None):
        r=client.post(f'/api/v1/tutoring/sessions/{ref}/agent-turns',headers=sh,json={'message':message,'requestKey':key or uuid.uuid4().hex,'guidedSetRef':guided_ref})
        assert r.status_code==200,r.text
        return r.json()
    return client,db,child,topic,ref,send


def feedback(request):
    data=json.loads(request.task);answer=data['studentAnswer']
    value=request.output_type(matches=[{'pointId':p['code'],'matched':True,'evidence':answer,'reason':'Meaning matches.'} for p in data['question']['markingPoints']],
        correctPoints=['Identifies the observation.'],mistakes=[],omissions=[],improvedAnswer='One spot indicates a pure substance; multiple spots indicate a mixture.',
        explanation='Link each observation to a conclusion.',uncertainty='Indicative interpretation.')
    return AIResult(value,'fixture','fixture-formative',None,AIUsage(10,20,30),1,1)


@pytest.mark.integration
def test_manual_feedback_resume_replay_and_completion(auth_client,monkeypatch):
    client,db,child,topic,ref,send=begin(auth_client,monkeypatch,True)
    calls=[]
    def invoke(db,settings,principal,request,op,generator):calls.append(request.prompt_name);return feedback(request)
    monkeypatch.setattr('app.services.tutor_agent._invoke',invoke)
    key=uuid.uuid4().hex;message='Give me 5 questions from '+topic.title
    state=send(message,key)['practiceSet']
    assert state['availableCount']==1 and state['requestedCount']==5
    assert 'markingGuidance' not in state['question']
    assert send(message,key)['practiceSet']==state and not calls
    assert send('Next question')['practiceSet']['position']==1
    response=send('My answer: One spot; separated dyes.')['practiceSet']
    assert response['feedback']['score']==2 and response['feedback']['indicative']
    assert len(calls)==1
    resumed=client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').json()
    assert resumed['answer']=='One spot; separated dyes.'
    assert resumed['feedback']['score']==2 and resumed['itemStatus']=='feedback'
    assert resumed['completedCount']==1
    assert send('Next question')['practiceSet']['status']=='completed'


@pytest.mark.integration
def test_retry_hint_reveal_withdrawal(auth_client,monkeypatch):
    client,db,child,topic,ref,send=begin(auth_client,monkeypatch)
    message='Give me 1 question from '+topic.title
    send(message)
    def failed(*args):raise DomainError('provider_timeout','Feedback unavailable.',503)
    monkeypatch.setattr('app.services.tutor_agent._invoke',failed)
    response=send('My answer: One spot.')['practiceSet']
    assert response['answer']=='One spot.' and response['feedback'] is None
    monkeypatch.setattr('app.services.tutor_agent._invoke',lambda db,settings,principal,request,op,generator:feedback(request))
    assert send('Retry feedback')['practiceSet']['feedback']['score']==2
    send('Next question');send(message)
    hint=send('Give me a hint')['practiceSet']
    assert hint['assisted'] and hint['itemStatus']=='awaiting_answer' and 'markingGuidance' not in hint['question']
    assert send('My answer: One spot.')['practiceSet']['summary']['maximumMarks']==0
    send('Next question');send(message)
    assert send('Show the answer for question 9(b)')['practiceSet']['itemStatus']=='awaiting_answer'
    revealed=send('Please show me the answer')['practiceSet'];assert revealed['itemStatus']=='revealed'
    assert send('My answer: copied')['practiceSet']['feedback'] is None
    send('Next question');send(message)
    release=db.scalar(select(TutorPaperRelease).where(TutorPaperRelease.snapshot["subjectId"].as_string()=="chemistry"));release.enabled=False;db.commit()
    assert send('Show answer')['practiceSet'] is None
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').status_code==409
    send('Stop practice')
    assert db.scalar(select(TutorQuestionSet).where(TutorQuestionSet.student_id==child.id, TutorQuestionSet.status=='active')) is None


@pytest.mark.integration
def test_generated_frozen_checked_private(auth_client,monkeypatch):
    client,db,child,topic,ref,send=begin(auth_client,monkeypatch)
    monkeypatch.setattr(sets,'_generation_context',lambda db,topics:([{'content':'Particles move randomly.'}],[]))
    calls=[]
    def invoke(db,settings,principal,request,op,generator):
        calls.append(request.prompt_name)
        if request.prompt_name=='formative-question-generation':
            value=request.output_type(prompt='Explain why gas particles spread throughout a container.',marks=1,
                markingPoints=[{'code':'G1','text':'Particles move randomly.'}],suggestedAnswer='Gas particles move randomly in all directions.',
                topicRefs=[topic.public_ref],difficulty='medium',requiresVisual=False)
        elif request.prompt_name=='formative-question-check':
            value=request.output_type(scientificallyCorrect=True,solvableFromQuestion=True,rubricConsistent=True,topicGrounded=True,originalWording=True,reason='Supported.')
        else:return feedback(request)
        return AIResult(value,'fixture','fixture-generation',None,AIUsage(10,20,30),1,1)
    # Exercise real invocation/quota commits between generation, validation
    # and saving the frozen item, while substituting only the external provider.
    monkeypatch.setattr('app.ai.router.AIAccountRouter.generate',
        lambda router,request,**kwargs:invoke(None,None,None,request,None,None))
    state=send('Generate 2 new questions from '+topic.title)['practiceSet']
    assert state['sourceKind']=='generated' and state['availableCount']==2
    assert 'suggestedAnswer' not in state['question']
    assert state['processing'] is False
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').json()['question']==state['question']
    assert len(calls)==2
    assert send('My answer: Particles move randomly.')['practiceSet']['feedback']['score']==1
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').json()['feedback']['score']==1
    assert db.scalar(select(TutorQuestionSet).where(TutorQuestionSet.student_id==child.id)).items[0]['provenance']['model']=='fixture-generation'
    chemistry_question = db.scalar(select(OfficialPaperReviewQuestion).join(
        TutorPaperRelease, TutorPaperRelease.question_id == OfficialPaperReviewQuestion.id
    ).where(TutorPaperRelease.snapshot['subjectId'].as_string() == 'chemistry'))
    assert len(db.scalars(select(OfficialPaperReviewQuestion).where(
        OfficialPaperReviewQuestion.workspace_id == chemistry_question.workspace_id)).all()) == 1
    assert client.get('/api/v1/tutoring/sessions/tutor_session_missing/question-set').status_code==404


@pytest.mark.integration
def test_question_set_owner_assets_and_formal_assessment_protection(auth_client,monkeypatch):
    from app.models import Assessment, User, StudentProfile
    from datetime import datetime,timedelta,timezone
    client,db,child,topic,ref,send=begin(auth_client,monkeypatch)
    selected=send('Give me 1 question from '+topic.title)['practiceSet']
    asset=selected['question']['assets'][0]['url']
    # The fixture crop has metadata but no physical image; missing files fail safely.
    assert client.get(asset).status_code==404
    from app.services.curriculum_plans import snapshot
    coverage=snapshot(db,'formal-test-'+uuid.uuid4().hex,child.id,'chemistry')
    active=Assessment(curriculum_snapshot_id=coverage.id,student_id=child.id,subject_id='chemistry',mode='mock',status='active',title='Formal test',
        target_marks=2,duration_minutes=10,started_at=datetime.now(timezone.utc),ends_at=datetime.now(timezone.utc)+timedelta(minutes=10))
    db.add(active);db.commit()
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').status_code==403
    assert client.get(asset).status_code==403
    active.status='expired';db.commit()
    sibling=User(username='sibling-'+uuid.uuid4().hex,display_name='Sibling',role='student',password_hash=child.password_hash,must_change_password=False)
    db.add(sibling);db.flush();db.add(StudentProfile(student_id=sibling.id,parent_id=db.get(StudentProfile,child.id).parent_id));db.commit()
    assert client.post('/api/v1/auth/login',json={'username':sibling.username,'password':'correct horse battery staple'}).status_code==200
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').status_code==404
    assert client.get(asset).status_code==404
    client.cookies.clear()
    assert client.get(f'/api/v1/tutoring/sessions/{ref}/question-set').status_code==401
    assert client.get(asset).status_code==401


@pytest.mark.integration
def test_generation_failed_check_never_serves_unchecked_question(auth_client,monkeypatch):
    client,db,child,topic,ref,send=begin(auth_client,monkeypatch)
    monkeypatch.setattr(sets,'_generation_context',lambda db,topics:([{'content':'Particles move randomly.'}],[]))
    def invoke(db,settings,principal,request,op,generator):
        if request.prompt_name=='formative-question-generation':
            value=request.output_type(prompt='Explain the motion of particles in a gas.',marks=1,
                markingPoints=[{'code':'G1','text':'Random motion.'}],suggestedAnswer='Gas particles move randomly.',
                topicRefs=[topic.public_ref],difficulty='medium',requiresVisual=False)
        else:value=request.output_type(scientificallyCorrect=False,solvableFromQuestion=True,rubricConsistent=True,topicGrounded=True,originalWording=True,reason='Not grounded enough.')
        return AIResult(value,'fixture','fixture-generation',None,AIUsage(1,1,2),1,1)
    monkeypatch.setattr('app.services.tutor_agent._invoke',invoke)
    value=send('Generate 2 new questions from '+topic.title)
    assert value['practiceSet']['question'] is None
    assert 'Retry generation' in value['followUpChoices']
    assert db.scalar(select(TutorQuestionSet).where(TutorQuestionSet.student_id==child.id)).items==[{},{}]

@pytest.mark.integration
def test_concept_request_never_substitutes_an_unrelated_paper_question(auth_client, monkeypatch):
    _, _, _, _, _, send = begin(auth_client, monkeypatch)
    for prompt in (
        "Can you give me a question from a past paper related to plant cells? Tell me what's the past paper also",
        "Give me 3 past-paper questions about plant cells.",
    ):
        result = send(prompt)
        assert "No released past-paper question matches “plant cells”" in result["content"]
        assert not result.get("pastPaper") and not result.get("practiceSet")
    result = send("Give me 2 past-paper questions about chromatograms.")
    state = result["practiceSet"]
    assert state["availableCount"] == 1
    assert "chromatogram" in state["question"]["prompt"].lower()


@pytest.mark.parametrize("message,expected", [
    ("Ask me a question from igcse chemistry paper?", None),
    ("Discuss 1C question 3(a)", None),
    ("Give me a question from a past paper related to plant cells. Name the paper.", "plant cells"),
    ("Give me 2 questions on plant cells from a past paper", "plant cells"),
    ("Give me 3 questions about plant cells and tell me which paper", "plant cells"),
])
def test_concept_phrase_identification(message, expected):
    assert sets.papers.requested_concept(message) == expected


def test_practice_reply_names_each_original_paper_and_distinguishes_generated_questions():
    from types import SimpleNamespace

    state = SimpleNamespace(
        sourceKind='official', position=1, availableCount=2, status='active', feedback=None,
        itemStatus='awaiting_answer', message='',
        question=dict(origin='Original past-paper question', label='5(b(ii))', marks=2,
                      sourceLabel='Pearson Edexcel Biology November 2020 1BR past paper', prompt='Fixture question.'),
    )
    assert 'November 2020 1BR past paper · Q5(b)(ii) · 2 marks' in sets._description(state)
    state.position = 2
    state.question.update(sourceLabel='Pearson Edexcel Biology January 2023 1BR past paper', label='7(a)', marks=1)
    assert 'January 2023 1BR past paper · Q7(a) · 1 mark**' in sets._description(state)
    state.sourceKind = 'generated'
    state.question.update(origin='AKURU-generated exam-style question', label='Generated 2',
                          sourceLabel='AKURU-generated exam-style question')
    assert 'AKURU-generated exam-style question · Generated 2 · 1 mark**' in sets._description(state)


def open_guided_session(client, headers, subject='chemistry'):
    response = client.post('/api/v1/tutoring/guided-practice/session', headers=headers, json={
        'subjectId': subject, 'requestKey': uuid.uuid4().hex,
    })
    assert response.status_code == 201, response.text
    return f'/api/v1/tutoring/guided-practice/sessions/{response.json()["sessionRef"]}'


@pytest.mark.integration
def test_guided_practice_catalog_exact_selection_and_ai_feedback(auth_client, monkeypatch):
    from app.models import TutorSession

    headers = {}
    client, db, child, topic, ref, _ = begin(auth_client, monkeypatch, student_headers=headers)
    guided_root = open_guided_session(client, headers)
    guided_session_ref = guided_root.rsplit('/', 1)[-1]
    session = db.scalar(select(TutorSession).where(TutorSession.public_ref == guided_session_ref))
    assert session.current_profile_version_id is None
    assert client.get('/api/v1/tutoring/guided-practice/session').json()['sessionRef'] == guided_session_ref
    assert {item['sessionRef'] for item in client.get('/api/v1/tutoring/sessions').json()['sessions']} == {ref}
    assert client.get(f'/api/v1/tutoring/sessions/{guided_session_ref}').status_code == 404
    assert client.get(f'/api/v1/tutoring/guided-practice/sessions/{ref}/question-set').status_code == 404

    def guided_send(message, key=None, guided_ref=None, complete=False):
        response = client.post(guided_root + '/agent-turns', headers=headers, json={
            'message': message, 'requestKey': key or uuid.uuid4().hex, 'guidedSetRef': guided_ref, 'completeGuidedRun': complete,
        })
        assert response.status_code == 200, response.text
        return response.json()
    catalog = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry')
    assert catalog.status_code == 200, catalog.text
    item, = catalog.json()
    assert item['topicRefs'] == [topic.public_ref]
    assert item['marks'] == 2
    assert set(item) == {'releaseId', 'paperId', 'paperTitle', 'questionLabel', 'marks', 'topicRefs', 'attemptCount', 'averageStars'}
    assert item['attemptCount'] == 0 and item['averageStars'] is None

    filters = {'subjectId': 'chemistry', 'topicRef': topic.public_ref}
    path = '/api/v1/tutoring/guided-practice/selection'
    page = client.get(path, params=filters)
    assert page.status_code == 200, page.text
    assert page.json() == {'rows': [item], 'matchingCount': 1, 'availableCount': 1,
                           'matchingMarks': 2, 'pageSize': 25}
    assert client.get(path, params={**filters, 'attempt': 'attempted'}).json()['matchingCount'] == 0
    assert client.get(path, params={**filters, 'budget': 1}).json() == {'queue': []}
    assert client.get(path, params={**filters, 'budget': 2}).json() == {
        'queue': [{'releaseId': item['releaseId'], 'marks': 2}]}
    assert client.get('/api/v1/tutoring/guided-practice/papers', params={'subjectId': 'chemistry'}).json() == [
        {'id': item['paperId'], 'title': item['paperTitle']}]
    assert client.get(path, params={'subjectId': 'chemistry'}).status_code == 422

    route = guided_root + '/question-set'
    payload = {'releaseId': item['releaseId'], 'requestKey': uuid.uuid4().hex}
    assert client.post(route, json=payload).status_code == 403
    response = client.post(route, headers=headers, json=payload)
    assert response.status_code == 201, response.text
    assert response.json()['guidedPractice']
    assert 'markingGuidance' not in response.json()['question']
    assert client.post(route, headers=headers, json=payload).json() == response.json()
    assert client.post(route, headers=headers, json={**payload, 'requestKey': uuid.uuid4().hex}).status_code == 409

    def invoke(db, settings, principal, request, operation, generator):
        if request.prompt_name == 'guided_past_paper_help':
            assert 'final answer' in request.instructions
            return AIResult(request.output_type(guidance='Look carefully at how many spots appear.'),
                'fixture', 'fixture-guidance', None, AIUsage(10, 20, 30), 1, 1)
        return feedback(request)

    monkeypatch.setattr('app.services.tutor_agent._invoke', invoke)
    monkeypatch.setattr('app.services.shared_practice_help.AIAccountRouter.generate',
        lambda self, request, **kwargs: AIResult(
            request.output_type(guidance='Look carefully at how many spots appear.'),
            'fixture', 'fixture-guidance', None, AIUsage(10, 20, 30), 1, 1))
    stale = client.post(guided_root + '/agent-turns', headers=headers, json={
        'message': 'My answer: stale', 'requestKey': uuid.uuid4().hex, 'guidedSetRef': 'another-set',
    })
    assert stale.status_code == 409
    guided_ref = response.json()['setRef']
    assert 'Look carefully' in guided_send('Give me a hint', guided_ref=guided_ref)['content']
    method = guided_send('Explain the method', guided_ref=guided_ref)
    assert 'Look carefully' in method['content']
    assert method['practiceSet']['answer'] is None
    def temporary_failure(*args):
        raise DomainError('provider_timeout', 'Feedback unavailable.', 503)
    monkeypatch.setattr('app.services.tutor_agent._invoke', temporary_failure)
    pending = guided_send('My answer: The hint shows there is one spot.', guided_ref=guided_ref)['practiceSet']
    assert pending['itemStatus'] == 'feedback_unavailable'
    assert pending['reward'] == {'stars': None, 'xp': 10}
    resumed = client.get(guided_root + '/question-set').json()
    assert resumed['reward'] == pending['reward']
    stats, = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry').json()
    assert stats['attemptCount'] == 1 and stats['averageStars'] is None

    monkeypatch.setattr('app.services.tutor_agent._invoke', invoke)
    answer = guided_send('Retry feedback', guided_ref=guided_ref)['practiceSet']
    assert answer['feedback']['score'] == 2
    assert answer['answer'] == 'The hint shows there is one spot.'
    assert answer['reward'] == {'stars': 5.0, 'xp': 50}
    from app.models import CommunityBlock, CommunityFollow, CommunityProfile, StudentProfile, User
    from app.services import community
    db.add(CommunityProfile(student_id=child.id, public_name='Practice author', enabled=True))
    viewers = []
    for name in ('First viewer', 'Second viewer', 'Non-follower'):
        viewer = User(username=uuid.uuid4().hex, display_name=name, role='student',
            password_hash=child.password_hash, must_change_password=False)
        db.add(viewer)
        db.flush()
        db.add(StudentProfile(student_id=viewer.id, parent_id=db.get(StudentProfile, child.id).parent_id))
        db.flush()
        db.add(CommunityProfile(student_id=viewer.id, public_name=name, enabled=True))
        viewers.append(viewer.id)
    db.flush()
    db.add_all(CommunityFollow(follower_id=viewer, followed_id=child.id) for viewer in viewers[:2])
    db.commit()
    assert guided_send('Next question', guided_ref=guided_ref, complete=True)['practiceSet']['status'] == 'completed'
    history_path = f'{guided_root}/question-set/{guided_ref}/review'
    reviewed = client.get(history_path)
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()['status'] == 'completed'
    assert reviewed.json()['answer'] == answer['answer']
    assert reviewed.json()['feedback'] == answer['feedback']
    assert client.get(f'{guided_root}/question-set/unknown/review').status_code == 404
    post, = community.practice_feed(db, viewers[0], 1)['posts']
    assert post['author'] == 'Practice author'
    assert community.practice_feed(db, viewers[2], 1)['posts'] == []
    for viewer in viewers[:2]:
        community.practice_heart(db, viewer, post['ref'], True)
    community.practice_heart(db, viewers[1], post['ref'], True)
    post, = community.practice_feed(db, viewers[0], 1)['posts']
    assert post['hearted'] and post['reactors'] == ['First viewer', 'Second viewer']
    community.practice_heart(db, viewers[0], post['ref'], False)
    db.add(CommunityBlock(blocker_id=viewers[0], blocked_id=viewers[1]))
    db.commit()
    assert community.practice_feed(db, viewers[0], 1)['posts'][0]['reactors'] == []

    starts_second = client.post(route, headers=headers, json={**payload,'requestKey': uuid.uuid4().hex})
    assert starts_second.status_code == 201, starts_second.text
    retry_ref = starts_second.json()['setRef']
    request_key = uuid.uuid4().hex
    repeated = guided_send('My answer: One spot.', key=request_key, guided_ref=retry_ref)
    assert guided_send('My answer: One spot.', key=request_key, guided_ref=retry_ref) == repeated
    assert guided_send('Next question', guided_ref=retry_ref)['practiceSet']['status'] == 'completed'
    stats, = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry').json()
    assert stats['attemptCount'] == 2 and stats['averageStars'] == 5
    from app.services.guided_rewards import totals
    assert totals(db, [child.id])[child.id] == 100
    chat, = client.get('/api/v1/tutoring/sessions').json()['sessions']
    assert chat['sessionRef'] == ref and chat['status'] == 'active' and chat['turns'] == []
    assert client.get('/api/v1/student/ai-coins').json()['xp'] == 100
    assert client.post(route, headers=headers, json={
        'releaseId': str(uuid.uuid4()), 'requestKey': uuid.uuid4().hex,
    }).status_code == 409


def test_guided_choice_fields_use_only_reviewed_options():
    options = sets._choice_options("Which row is correct?\nRow | Food | Enzyme\nA | Starch | Amylase\nB | Fat | Iodine\nC | Sugar | Pepsin\nD | Protein | Lipase")
    assert [option['value'] for option in options] == list('ABCD')
    assert options[0]['label'] == ''
    assert [choice['value'] for choice in sets._choice_options(
        '| Row | Food |\n| A | Starch |\n| B | Fat |\n| C | Sugar |\n| D | Protein |')] == list('ABCD')
    assert sets._choice_options('Compare A and B.') == []


@pytest.mark.integration
def test_guided_working_is_private_and_used_for_feedback(auth_client, monkeypatch):
    import base64
    from io import BytesIO

    from PIL import Image

    client, admin_headers, db, paper_root, child, _, _, _, _ = _ready(auth_client, monkeypatch)
    released = client.post(paper_root + '/questions/1/chat-release', headers=admin_headers,
        json={'partLabel': 'a', 'revision': 1, 'confirmSelfContained': True})
    assert released.status_code == 200, released.text
    login = client.post('/api/v1/auth/login', json={
        'username': child.username, 'password': 'correct horse battery staple',
    })
    assert login.status_code == 200, login.text
    headers = {'X-CSRF-Token': login.json()['csrfToken']}
    assert client.get('/api/v1/tutoring/session-options').json()['profiles'] == []
    root = open_guided_session(client, headers) + '/question-set'
    release = db.scalar(select(TutorPaperRelease).where(
        TutorPaperRelease.snapshot['subjectId'].as_string() == 'chemistry'))
    started = client.post(root, headers=headers, json={'releaseId': str(release.id), 'requestKey': uuid.uuid4().hex})
    assert started.status_code == 201, started.text
    path = root + '/' + started.json()['setRef']
    data = BytesIO()
    Image.new('RGB', (20, 30), 'white').save(data, format='PNG')
    original = data.getvalue()
    from app.main import app
    from app.models import DocumentAsset
    from app.storage.factory import get_storage
    storage = app.dependency_overrides[get_storage]()
    parts = release.snapshot['sharedVisuals'] + release.snapshot['part']['visualAssetIds']
    for asset_id in parts:
        asset = db.get(DocumentAsset, uuid.UUID(asset_id))
        storage.put(asset.object_key, original, 'image/png')
    payload = {'answer': '', 'requestKey': uuid.uuid4().hex, 'filename': 'my-working.png',
               'contentType': 'image/png', 'fileBase64': base64.b64encode(original).decode()}
    assert client.post(path + '/answer-with-working', json=payload).status_code == 403
    rejected = client.post(path + '/answer-with-working', headers=headers, json={
        **payload, 'requestKey': uuid.uuid4().hex, 'fileBase64': 'abcd',
    })
    assert rejected.status_code == 200 and rejected.json()['practiceSet']['answer'] is None
    assert client.get(path + '/working').status_code == 404

    calls = []
    def invoke(db, settings, principal, request, operation, generator):
        calls.append(request.prompt_name)
        assert request.pages[0].image_data_url == 'data:image/png;base64,' + payload['fileBase64']
        value = request.output_type(readable=True, correctPoints=['Shows working.'], mistakes=[],
            omissions=[], improvedAnswer='Count the number of spots.',
            explanation='Compare the number of spots shown.', uncertainty='')
        return AIResult(value, 'fixture', 'fixture-vision', None, AIUsage(10, 20, 30), 1, 1)
    monkeypatch.setattr('app.services.tutor_agent._invoke', invoke)
    response = client.post(path + '/answer-with-working', headers=headers, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()['practiceSet']
    assert result['working'] == {'name': 'my-working.png'}, response.text
    assert result['answer'] == '' and result['feedback']['score'] is None
    assert result['reward'] == {'xp': 10, 'stars': None}
    assert result['feedback']['correctPoints'] == ['Shows working.']
    assert calls == ['guided-working-feedback']
    assert client.post(path + '/answer-with-working', headers=headers, json=payload).json() == response.json()
    assert calls == ['guided-working-feedback']
    download = client.get(path + '/working')
    assert download.content == original and download.headers['cache-control'] == 'private, no-store'
    assert client.get(root + '/wrong-set/working').status_code == 404


def test_guided_selection_paginates_after_filtering_and_counts_full_marks(monkeypatch):
    from app.services import guided_practice
    items = [
        {'paperTitle': 'Biology Paper', 'releaseId': str(i), 'questionLabel': f'{i}(a)',
         'marks': (i % 3) + 1, 'attemptCount': i % 2, 'averageStars': 4 if i % 2 else None}
        for i in range(1, 62)
    ]
    monkeypatch.setattr(guided_practice, 'catalog', lambda *args, **kwargs: items)
    page = guided_practice.selection(None, None, None, 'biology', topic_refs=('topic',),
                                     attempt='attempted', page=2, order='marks-descending')
    attempted = [row for row in items if row['attemptCount']]
    assert len(page['rows']) == 6
    assert page['matchingCount'] == len(attempted)
    assert page['matchingMarks'] == sum(row['marks'] for row in attempted)
    assert page['availableCount'] == len(items)
    queue = guided_practice.selection(None, None, None, 'biology', topic_refs=('topic',),
                                      budget=20, order='marks-descending')['queue']
    assert sum(row['marks'] for row in queue) == 20
    assert len(queue) < 25


@pytest.mark.integration
def test_guided_feedback_pilot_preserves_hint_and_awards_xp_once(auth_client, monkeypatch):
    from app.models import StudentRollout
    from app.services.guided_rewards import totals

    client, admin_headers, db, root, child, topic, *_ = _ready(auth_client, monkeypatch)
    assert client.post(root + '/questions/1/chat-release', headers=admin_headers,
                       json={'partLabel': 'a', 'revision': 1, 'confirmSelfContained': True}).status_code == 200
    db.add(StudentRollout(student_id=child.id, premier=True))
    db.commit()
    pilot_path = '/api/v1/admin/practice/feedback/access/' + child.public_ref
    assert client.get(pilot_path).json() == {'premier': True, 'enabled': False}
    assert client.post(pilot_path, headers=admin_headers, json={'enabled': True}).status_code == 200
    assert client.post('/api/v1/admin/student-navigation/community?category=premier',
                       headers=admin_headers, json={'visible': False}).status_code == 200
    assert client.get('/api/v1/admin/student-navigation').json()['community'] is True
    headers, _ = _login_student(client, child, topic)
    assert client.get('/api/v1/student/ai-coins').json()['navigation']['community'] is False
    guided_root = open_guided_session(client, headers)
    release, = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry').json()

    def start_question():
        response = client.post(guided_root + '/question-set', headers=headers,
                               json={'releaseId': release['releaseId'], 'requestKey': uuid.uuid4().hex})
        assert response.status_code == 201, response.text
        return response.json()['setRef']

    def turn(command, set_ref):
        response = client.post(guided_root + '/agent-turns', headers=headers, json={
            'message': command, 'requestKey': uuid.uuid4().hex, 'guidedSetRef': set_ref,
        })
        assert response.status_code == 200, response.text
        return response.json()

    def invoke(db, settings, principal, request, operation, generator):
        if request.prompt_name == 'shared-practice-reveal':
            return AIResult(request.output_type(answer='One spot means the substance is pure.'),
                            'fixture', 'fixture-answer', None, AIUsage(10, 20, 30), 1, 1)
        return AIResult(request.output_type(guidance='Look carefully at how many spots appear.'),
                        'fixture', 'fixture-guidance', None, AIUsage(10, 20, 30), 1, 1)

    monkeypatch.setattr('app.services.tutor_agent._invoke', invoke)
    monkeypatch.setattr('app.services.shared_practice_help.AIAccountRouter.generate',
        lambda self, request, **kwargs: invoke(db, None, None, request, None, None))
    first = start_question()
    hint = turn('Give me a hint', first)
    path = '/api/v1/practice/feedback'
    view = '/api/v1/admin/practice/feedback'
    payload = {'setRef': first, 'rating': 5, 'areas': ['hint'], 'responseRef': hint['turnRef']}
    assert client.get(view).status_code == 403
    assert client.post(path, json=payload).status_code == 403
    assert client.post(path, headers=headers, json={**payload, 'responseRef': 'invalid'}).status_code == 422
    saved = client.post(path, headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()['xpAwarded'] == 10
    assert client.post(path, headers=headers, json=payload).json()['xpAwarded'] == 0
    turn('Explain the method', first)
    revealed = turn('Show answer', first)['practiceSet']
    assert revealed['question']['suggestedAnswer'] == 'One spot means the substance is pure.'
    assert revealed['assisted'] and revealed['feedback'] is None
    turn('Next question', first)
    second = start_question()
    assert client.post(path, headers=headers, json={'setRef': second, 'rating': 1}).json()['xpAwarded'] == 0
    assert totals(db, [child.id])[child.id] == 10

    _, username, password = auth_client
    login = client.post('/api/v1/auth/login', json={'username': username, 'password': password})
    csrf = {'X-CSRF-Token': login.json()['csrfToken']}
    assert client.post(pilot_path, headers=csrf, json={'enabled': False}).status_code == 200
    distribution = client.get(view, params={'area': 'hint', 'rating': 5}).json()['items'][0]['distribution']
    assert distribution == {'1': 1, '2': 0, '3': 0, '4': 0, '5': 1}
    detail_path = view + '/' + saved.json()['id']
    report = client.get(detail_path).json()
    assert report['context']['exchanges'] == [{'ref': hint['turnRef'], 'text': hint['content']}]
    assert report['context']['answerRevealed'] is False
    assert client.patch(detail_path, headers=csrf, json={'status': 'resolved', 'note': 'Reviewed'}).status_code == 200

    login = client.post('/api/v1/auth/login', json={'username': child.username, 'password': password})
    assert client.post(path, headers={'X-CSRF-Token': login.json()['csrfToken']}, json=payload).status_code == 403


@pytest.mark.integration
def test_practice_tutor_reuses_teaching_and_keeps_turns_separate(auth_client, monkeypatch):
    from app.config import get_settings
    from app.main import app
    from app.models import TutorSession
    from app.repositories import tutor_agent as repository

    client, admin_headers, db, root, child, topic, *_, settings = _ready(auth_client, monkeypatch)
    settings = settings.model_copy(update={"tutor_supplementary_enabled": True})
    app.dependency_overrides[get_settings] = lambda: settings
    assert client.post(root + '/questions/1/chat-release', headers=admin_headers,
                       json={'partLabel': 'a', 'revision': 1, 'confirmSelfContained': True}).status_code == 200
    headers, chat_ref = _login_student(client, child, topic)
    guided_root = open_guided_session(client, headers)
    release, = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry').json()
    started = client.post(guided_root + '/question-set', headers=headers,
                          json={'releaseId': release['releaseId'], 'requestKey': uuid.uuid4().hex})
    assert started.status_code == 201, started.text
    set_ref = started.json()['setRef']
    path = '/api/v1/practice/tutor/' + set_ref
    assert client.get(path).json() == {'turns': []}
    assert client.get('/api/v1/practice/tutor/wrong-occurence').status_code == 404
    assert client.post(path + '/turns', json={'message': 'Explain chromatography', 'requestKey': uuid.uuid4().hex}).status_code == 403
    tasks = []

    def invoke(db, settings, principal, request, operation, generator):
        tasks.append(json.loads(request.task))
        return AIResult(request.output_type(answerBasis='supplementary', additionalContent='Chromatography separates substances.',
                                            groundedContent='', boundaryContent='', citationRefs=[],
                                            followUpChoices=[], proposedSignals=[]),
                        'fixture', 'fixture-teaching', None, AIUsage(10, 20, 30), 1, 1)

    monkeypatch.setattr('app.services.tutor_agent._invoke', invoke)
    payload = {'message': 'How does this question connect to what I have learned?', 'requestKey': uuid.uuid4().hex}
    first = client.post(path + '/turns', headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert 'Chromatography separates' in first.json()['content']
    assert tasks[0]['practiceQuestionContext']['prompt']
    assert set(tasks[0]['practiceQuestionContext']) == {'prompt', 'stem', 'topics', 'visuals'}
    assert client.post(path + '/turns', headers=headers, json=payload).json() == first.json()
    follow = client.post(path + '/turns', headers=headers,
                         json={'message': 'Why does it work?', 'requestKey': uuid.uuid4().hex})
    assert follow.status_code == 200, follow.text
    assert len(tasks) == 2 and tasks[1]['recentTranscript']
    assert len(client.get(path).json()['turns']) == 4
    chat = db.scalar(select(TutorSession).where(TutorSession.public_ref == chat_ref))
    assert repository.recent(db, chat.id) == []
    assert client.get(guided_root + '/question-set').json()['answer'] is None
    from app.models import StudentRollout
    db.add(StudentRollout(student_id=child.id, premier=True, practice_feedback=True))
    db.commit()
    report = client.post('/api/v1/practice/feedback', headers=headers, json={
        'setRef': set_ref, 'rating': 4, 'areas': ['tutor'], 'responseRef': follow.json()['turnRef'],
    })
    assert report.status_code == 200, report.text
    _, username, password = auth_client
    client.post('/api/v1/auth/login', json={'username': username, 'password': password})
    assert client.get(path).status_code == 403
    reviewed = client.get('/api/v1/admin/practice/feedback/' + report.json()['id']).json()
    assert reviewed['context']['exchanges'][-1]['studentMessage'] == 'Why does it work?'
    assert reviewed['context']['exchanges'][-1]['text'] == follow.json()['content']


@pytest.mark.integration
def test_shared_help_cross_student_cache_and_month_close(auth_client, monkeypatch):
    from datetime import datetime, timezone
    from decimal import Decimal
    from app.models import AIInvocation, SharedPracticeHelp, StudentCoinEvent, StudentProfile, StudentProgression, StudentSubject, User
    from app.services import shared_practice_help

    client, admin_headers, db, root, child, topic, *_ = _ready(auth_client, monkeypatch)
    assert client.post(root + '/questions/1/chat-release', headers=admin_headers,
                       json={'partLabel': 'a', 'revision': 1, 'confirmSelfContained': True}).status_code == 200
    profile = db.get(StudentProfile, child.id)
    other = User(username=f'second-{uuid.uuid4().hex}', display_name='Second learner',
                 role='student', password_hash=child.password_hash, must_change_password=False)
    db.add(other)
    db.flush()
    db.add(StudentProfile(student_id=other.id, parent_id=profile.parent_id, past_paper_chat_enabled=True))
    db.flush()
    db.add_all([StudentSubject(student_id=other.id, subject_id='chemistry'),
                StudentProgression(student_id=other.id, course_id='igcse', grade=10, term=1, is_current=True)])
    db.commit()
    requests = []

    def generate(self, request, **kwargs):
        requests.append(json.loads(request.task))
        return AIResult(request.output_type(guidance='Think about what each spot represents.'),
                        'fixture', 'fixture-shared', None, AIUsage(10, 20, 30), 1, 1)

    monkeypatch.setattr('app.services.shared_practice_help.AIAccountRouter.generate', generate)
    monkeypatch.setattr('app.services.student_coins.estimate', lambda *args: '0.02')
    for learner in (child, other):
        headers, _ = _login_student(client, learner, topic)
        guided = open_guided_session(client, headers)
        released, = client.get('/api/v1/tutoring/guided-practice/catalog?subjectId=chemistry').json()
        question = client.post(guided + '/question-set', headers=headers, json={
            'releaseId': released['releaseId'], 'requestKey': uuid.uuid4().hex,
        }).json()
        times = 2 if learner.id == child.id else 1
        for _ in range(times):
            result = client.post(guided + '/agent-turns', headers=headers, json={
                'message': 'Give me a hint', 'guidedSetRef': question['setRef'], 'requestKey': uuid.uuid4().hex,
            })
            assert result.status_code == 200, result.text
            assert 'what each spot represents' in result.json()['content']
    assert len(requests) == 1
    entry = db.scalar(select(SharedPracticeHelp))
    call = db.get(AIInvocation, entry.invocation_id)
    assert call.actor_id is None
    assert not db.scalar(select(StudentCoinEvent).where(StudentCoinEvent.student_id.in_((child.id, other.id))))
    expected = {child.id: Decimal('0.01'), other.id: Decimal('0.01')}
    assert dict(shared_practice_help.split(db, entry)) == expected
    assert shared_practice_help.month_of(datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc)) == '2027-01'
    next_year = datetime(2100, 1, 1, tzinfo=timezone.utc)
    shared_practice_help.close_months(db, next_year)
    shared_practice_help.close_months(db, next_year)
    assert entry.closed and dict(shared_practice_help.split(db, entry)) == expected
    _, username, password = auth_client
    client.post('/api/v1/auth/login', json={'username': username, 'password': password})
    report = client.get('/api/v1/admin/ai-coins/monthly-costs?period=all')
    assert report.status_code == 200, report.text
    assert Decimal(report.json()['overall']['sharedUsd']) >= Decimal('0.02')
    assert report.json()['overall']['combinedRate'] is None
