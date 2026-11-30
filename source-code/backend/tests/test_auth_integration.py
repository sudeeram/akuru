import base64
import json
import uuid
from io import BytesIO
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pymupdf as fitz
import pytest
from PIL import Image as PILImage
from pydantic import SecretStr
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models import (
    AIInvocation, AIProviderAccount, Assessment, AssessmentAnswer, AssessmentBlueprint, AssessmentCurriculumSnapshot, AssessmentQuestion, AssessmentResult, AuditEvent, CurriculumPlan, Document, DocumentAsset, DocumentBlock, DocumentEvent, DocumentJob,
    DocumentPage, DocumentVersion, StudentAIQuota, StudentAIUsage, StudentProfile,
    ExaminerCommentVersion, MarkSchemeEntryVersion, OfficialMaterialVersion, OfficialQuestionTopicMapping, OfficialQuestionVersion,
    RetrievalChunk, CurriculumPlanTopic, StudentProgression, StudentSubject,
    AuthSession, EducationalMedia, EvaluationCorpus, EvaluationRelease, EvaluationRun, FamilyUsageEvent, ImprovementRecommendation, PasswordResetReceipt, StudyPlan, StudyPlanItem, Textbook, TextbookGroup, TextbookStructureVersion, TextbookTopic, TextbookTopicContentVersion, TextbookTopicDocument, TutorLearnerContextLog, TutorProfile, TutorProfileVersion, TutorRealtimeConnection, TutorSafetyEvent, TutorSession, TutorSessionProfileEvent, TutorSessionSummary, TutorTurn, User, WeaknessDiagnosis,
)
from app.security import hash_password
from app.services.curriculum_plans import snapshot
from app.queue.factory import get_document_queue
from app.services import document_processing
from app.services import assessment_marking
from app.services import assessment_working
from app.services import weaknesses
from app.services import assessments
from app.services import documents as document_service
from app.services import tutor_agent
from app.services import tutor_realtime
from app.config import Settings, get_settings
from app.ai.base import AIResult, AIUsage
from app.storage.factory import get_storage
from app.storage.local import LocalObjectStorage
from app.services.embeddings import embed_texts


class FakeDocumentQueue:
    def __init__(self):
        self.job_ids: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.job_ids.append(job_id)

    def dequeue(self, timeout_seconds: int = 5) -> uuid.UUID | None:
        return self.job_ids.pop(0) if self.job_ids else None


def _create_quota_test_student(client, headers, parent_id: str, suffix: str) -> tuple[dict, str]:
    password = f"temporary student password {suffix}"
    response = client.post("/api/v1/admin/accounts", headers=headers, json={
        "username": f"quota-{suffix}", "name": f"Quota Student {suffix}", "password": password,
        "role": "student", "parentId": parent_id, "level": "iGCSE", "grade": "Grade 10",
        "term": "Term1", "progression": ["Grade 10|Term1"], "subjects": ["maths"],
    })
    assert response.status_code == 201
    return response.json(), password


@pytest.fixture
def auth_client(tmp_path):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    username = f"test-admin-{uuid.uuid4().hex}"
    password = "correct horse battery staple"
    session.add(User(
        username=username,
        display_name="Security Test Admin",
        role="admin",
        password_hash=hash_password(password),
        must_change_password=False,
    ))
    session.commit()

    def override_db():
        yield session

    storage = LocalObjectStorage(tmp_path / "private-documents")
    queue = FakeDocumentQueue()

    def override_storage():
        return storage

    def override_queue():
        return queue

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_storage] = override_storage
    app.dependency_overrides[get_document_queue] = override_queue
    client = TestClient(app, base_url="http://localhost", client=(f"test-{uuid.uuid4().hex}", 50000))
    try:
        yield client, username, password
    finally:
        app.dependency_overrides.clear()
        session.close()
        transaction.rollback()
        connection.close()


@pytest.mark.integration
def test_login_protected_routes_and_logout(auth_client) -> None:
    client, username, password = auth_client
    assert client.get("/api/v1/catalog").status_code == 401
    assert client.get("/api/v1/assessments/admin/audit").status_code == 401
    assert client.get("/api/v1/operations/admin/status").status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": username, "password": "wrong-password"}).status_code == 401

    login = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert login.status_code == 200
    payload = login.json()
    assert client.get("/api/v1/operations/admin/status").status_code == 200
    assert client.get("/api/v1/assessments/admin/audit").status_code == 200
    assert payload["user"] == {
        "id": payload["user"]["id"], "username": username,
        "name": "Security Test Admin", "role": "admin",
        "mustChangePassword": False,
    }
    assert "password_hash" not in payload["user"]
    assert "password" not in payload["user"]
    assert "HttpOnly" in login.headers["set-cookie"]
    assert "SameSite=strict" in login.headers["set-cookie"]

    assert client.get("/api/v1/auth/me").status_code == 200
    ui_features = client.get("/api/v1/admin/ui-features")
    assert ui_features.status_code == 200
    assert ui_features.json()["allowed"] is True
    assert ui_features.json()["user"]["role"] == "admin"
    assert client.get("/ready").json() == {"status": "ready", "database": "connected"}
    catalog = client.get("/api/v1/catalog")
    assert catalog.status_code == 200
    assert [course["id"] for course in catalog.json()["courses"] if course["phase1Active"]] == ["igcse"]

    assert client.post("/api/v1/auth/logout").status_code == 403
    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": payload["csrfToken"]})
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.integration
def test_rejects_untrusted_origins(auth_client) -> None:
    client, username, password = auth_client
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert response.json() == {
        "error": {"code": "origin_not_allowed", "message": "Origin not allowed.", "details": []}
    }

    known = client.post("/api/v1/auth/login", json={
        "username": username, "password": "wrong-password"})
    unknown = client.post("/api/v1/auth/login", json={
        "username": f"unknown-{uuid.uuid4().hex}", "password": "wrong-password"})
    assert known.status_code == unknown.status_code == 401
    assert known.json() == unknown.json() == {
        "error": {"code": "invalid_credentials",
                  "message": "The username or password is incorrect.", "details": []}}


@pytest.mark.integration
def test_visual_reference_prefilled_labels_need_explicit_confirmation(auth_client) -> None:
    client, username, password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    session = next(app.dependency_overrides[get_db]())
    admin = session.scalar(select(User).where(User.username == username))
    token = uuid.uuid4().hex
    book = Textbook(course_id="igcse", subject_id="chemistry", title=f"Visual review {token}",
        edition="2026", publisher="AKURU", group_label="unit", status="draft", created_by=admin.id)
    session.add(book); session.flush()
    group = TextbookGroup(textbook_id=book.id, code="1", title="Unit 1", sequence=1, status="draft")
    session.add(group); session.flush()
    topic = TextbookTopic(textbook_id=book.id, group_id=group.id, course_id="igcse",
        subject_id="chemistry", code="1", title="States of Matter", sequence=1, status="draft")
    session.add(topic); session.flush()
    document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
        title="Original scan", original_filename="original-scan.pdf",
        object_key=f"tests/{token}.pdf", mime_type="application/pdf", sha256=(token * 2)[:64],
        review_state="pending", uploaded_by=admin.id, size_bytes=10)
    session.add(document); session.flush()
    version = DocumentVersion(document_id=document.id, version_number=1,
        original_filename=document.original_filename, object_key=f"tests/{token}-v1.pdf",
        mime_type="application/pdf", sha256=(token[::-1] * 2)[:64], size_bytes=10,
        status="needs_review", uploaded_by=admin.id)
    session.add(version); session.flush()
    link = TextbookTopicDocument(topic_id=topic.id, document_version_id=version.id,
        document_id=document.id, role="visual_reference", sequence=1,
        review_status="needs_review", created_by=admin.id)
    session.add(link)
    for number in (1, 2):
        asset = DocumentAsset(document_version_id=version.id, asset_kind="page_render",
            object_key=f"tests/{token}-{number}.png", mime_type="image/png",
            sha256=(f"{number}{token}" * 2)[:64], size_bytes=10,
            page_number=number, bounding_box={})
        session.add(asset); session.flush()
        page = DocumentPage(document_version_id=version.id, page_number=number,
            printed_page_label=str(number + 1), width_points=100, height_points=100,
            render_asset_id=asset.id, extraction_method="ocr", confidence=0.6,
            needs_review=True, page_metadata={})
        session.add(page); session.flush()
        session.add(DocumentBlock(document_version_id=version.id, page_id=page.id,
            sequence_number=1, block_kind="paragraph", text="Unreviewed OCR",
            bounding_box={}, extraction_method="ocr", confidence=0.6,
            needs_review=True, block_metadata={}))
    session.commit()
    path = f"/api/v1/documents/{document.id}/extraction/visual-reference/confirm-page-labels"
    assert client.post(path, headers=headers, json={"confirmAllSavedLabels": False}).status_code == 422
    assert client.post(path, json={"confirmAllSavedLabels": True}).status_code == 403
    first = session.scalar(select(DocumentPage).where(
        DocumentPage.document_version_id == version.id, DocumentPage.page_number == 1))
    one = client.post(f"/api/v1/documents/{document.id}/extraction/pages/{first.id}",
        headers=headers, json={"printedPageLabel": "2"})
    assert one.status_code == 200
    session.refresh(link); session.refresh(document)
    assert link.review_status == "needs_review" and document.review_state == "pending"
    confirmed = client.post(path, headers=headers, json={"confirmAllSavedLabels": True})
    assert confirmed.status_code == 200
    assert all(page["metadata"].get("printedPageLabelConfirmed") is True
               for page in confirmed.json()["pages"])
    session.refresh(link); session.refresh(document); session.refresh(version)
    assert link.review_status == "ready" and document.review_state == "reviewed"
    assert version.status == "completed"
    assert session.scalar(select(DocumentBlock).where(
        DocumentBlock.document_version_id == version.id, DocumentBlock.needs_review.is_(True)))
    assert session.scalar(select(DocumentEvent).where(
        DocumentEvent.document_version_id == version.id,
        DocumentEvent.event_type == "visual_reference_page_labels_confirmed"))
    document.review_state = "published"
    session.commit()
    block = session.scalar(select(DocumentBlock).where(DocumentBlock.page_id == first.id))
    assert client.post(f"/api/v1/documents/{document.id}/extraction/pages/{first.id}",
        headers=headers, json={"printedPageLabel": "3"}).status_code == 409
    assert client.post(f"/api/v1/documents/{document.id}/extraction/blocks/{block.id}",
        headers=headers, json={"kind": "paragraph", "text": "Changed published evidence",
            "latex": None, "sequenceNumber": 1}).status_code == 409
    assert client.post(f"/api/v1/documents/{document.id}/final-review/confirm",
        headers=headers, json={"confirmComplete": True}).status_code == 409
    session.refresh(first); session.refresh(block)
    assert first.printed_page_label == "2" and block.text == "Unreviewed OCR"


def test_published_textbook_review_revision_preserves_source_and_allows_multiple_edits(auth_client) -> None:
    client, username, password = auth_client
    headers = {"X-CSRF-Token": client.post("/api/v1/auth/login", json={
        "username": username, "password": password}).json()["csrfToken"]}
    session = next(app.dependency_overrides[get_db]())
    storage = app.dependency_overrides[get_storage]()
    admin = session.scalar(select(User).where(User.username == username))
    token = uuid.uuid4().hex
    book = Textbook(course_id="igcse", subject_id="chemistry", title=f"Revision {token}",
        edition="2026", publisher="AKURU", group_label="unit", status="published", created_by=admin.id)
    session.add(book); session.flush()
    group = TextbookGroup(textbook_id=book.id, code="1", title="Unit 1", sequence=1, status="published")
    session.add(group); session.flush()
    topic = TextbookTopic(textbook_id=book.id, group_id=group.id, course_id="igcse",
        subject_id="chemistry", code="1", title="States", sequence=1, status="published")
    session.add(topic); session.flush()
    pdf = fitz.open(); pdf.new_page(); source_bytes = pdf.tobytes(); pdf.close()
    document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
        title="States", original_filename="states.pdf", object_key=f"tests/{token}.pdf",
        mime_type="application/pdf", sha256=__import__("hashlib").sha256(source_bytes).hexdigest(),
        review_state="published", uploaded_by=admin.id, size_bytes=len(source_bytes), edition="2026")
    session.add(document); session.flush()
    version = DocumentVersion(document_id=document.id, version_number=1,
        original_filename="states.pdf", object_key=f"tests/{token}.pdf",
        mime_type="application/pdf", sha256=document.sha256, size_bytes=len(source_bytes),
        status="completed", uploaded_by=admin.id)
    session.add(version); session.flush()
    storage.put(version.object_key, source_bytes, version.mime_type)
    asset = DocumentAsset(document_version_id=version.id, asset_kind="page_render",
        object_key=f"tests/{token}.png", mime_type="image/png", sha256=token * 2,
        size_bytes=8, page_number=1, bounding_box={})
    session.add(asset); session.flush()
    storage.put(asset.object_key, b"PNGDATA1", asset.mime_type)
    page = DocumentPage(document_version_id=version.id, page_number=1,
        printed_page_label="2", width_points=100, height_points=100,
        render_asset_id=asset.id, native_text="", extraction_method="ocr",
        confidence=1, needs_review=False, page_metadata={"paragraphReconstructionVersion": "1"})
    session.add(page); session.flush()
    originals = []
    for index, content in enumerate(("Solids have fixed shape.", "Liquids flow."), 1):
        block = DocumentBlock(document_version_id=version.id, page_id=page.id,
            sequence_number=index, block_kind="paragraph", text=content,
            bounding_box={}, extraction_method="ocr", confidence=1,
            needs_review=False, block_metadata={"adminReviewed": True})
        session.add(block); session.flush(); originals.append(block)
    session.add(DocumentJob(document_id=document.id, document_version_id=version.id,
        stage="deterministic_extraction", status="completed", progress=100,
        attempt_count=1, extraction_version="test-v1", max_seconds=30,
        max_memory_mb=128, max_pages=10, result_data={},
        completed_at=datetime.now(timezone.utc)))
    link = TextbookTopicDocument(topic_id=topic.id, document_version_id=version.id,
        document_id=document.id, role="primary", sequence=1,
        review_status="published", created_by=admin.id)
    session.add(link); session.commit()
    route = f"/api/v1/documents/{document.id}/review-revision"
    assert client.post(route).status_code == 403
    revision = client.post(route, headers=headers)
    assert revision.status_code == 201, revision.text
    new_id = revision.json()["id"]
    assert client.post(route, headers=headers).status_code == 409
    copied = client.get(f"/api/v1/documents/{new_id}/extraction").json()
    assert [block["text"] for block in copied["pages"][0]["blocks"]] == [block.text for block in originals]
    for block, text in zip(copied["pages"][0]["blocks"], ("Solids keep their shape.", "Liquids can flow.")):
        changed = client.post(f"/api/v1/documents/{new_id}/extraction/blocks/{block['id']}",
            headers=headers, json={"kind": "paragraph", "text": text,
                "latex": None, "sequenceNumber": block["sequenceNumber"]})
        assert changed.status_code == 200, changed.text
    assert [block.text for block in originals] == ["Solids have fixed shape.", "Liquids flow."]
    session.refresh(link)
    assert link.review_status == "superseded"
    revised_link = session.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.document_id == uuid.UUID(new_id)))
    assert revised_link.review_status == "ready"
    assert client.get(f"/api/v1/documents/{new_id}/final-review").json()["confirmed"] is False
    confirmed = client.post(f"/api/v1/documents/{new_id}/final-review/confirm",
        headers=headers, json={"confirmComplete": True})
    assert confirmed.status_code == 200 and confirmed.json()["confirmed"] is True
    assert client.post(f"/api/v1/documents/{document.id}/extraction/blocks/{originals[0].id}",
        headers=headers, json={"kind": "paragraph", "text": "Corrupt",
            "latex": None, "sequenceNumber": 1}).status_code == 409


def test_review_completion_handles_page_only_unattached_and_terminal_documents(auth_client) -> None:
    client, username, password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    session = next(app.dependency_overrides[get_db]())
    admin = session.scalar(select(User).where(User.username == username))

    def document_version(label: str, review_state: str = "pending", status: str = "needs_review"):
        token = uuid.uuid4().hex
        document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
            title=label, original_filename=f"{label}.pdf", object_key=f"tests/{token}.pdf",
            mime_type="application/pdf", sha256=(token * 2)[:64], review_state=review_state,
            uploaded_by=admin.id, size_bytes=10)
        session.add(document); session.flush()
        version = DocumentVersion(document_id=document.id, version_number=1,
            original_filename=f"{label}.pdf", object_key=f"tests/{token}-v1.pdf",
            mime_type="application/pdf", sha256=((token[::-1]) * 2)[:64],
            size_bytes=10, status=status, uploaded_by=admin.id)
        session.add(version); session.flush()
        asset = DocumentAsset(document_version_id=version.id, asset_kind="page_render",
            object_key=f"tests/{token}.png", mime_type="image/png", sha256=(token * 2)[:64],
            size_bytes=10, page_number=1, bounding_box={})
        session.add(asset); session.flush()
        page = DocumentPage(document_version_id=version.id, page_number=1,
            width_points=100, height_points=100, render_asset_id=asset.id,
            native_text="", extraction_method="native", confidence=1.0, needs_review=True,
            page_metadata={})
        session.add(page); session.commit()
        return document, version, page

    document, version, page = document_version("page-only")
    blank = client.post(f"/api/v1/documents/{document.id}/extraction/pages/{page.id}",
                        headers=headers, json={"printedPageLabel": ""})
    assert blank.status_code == 200
    session.refresh(document); session.refresh(version); session.refresh(page)
    assert page.needs_review is True
    assert document.review_state == "pending" and version.status == "needs_review"
    response = client.post(f"/api/v1/documents/{document.id}/extraction/pages/{page.id}",
                           headers=headers, json={"printedPageLabel": "1"})
    assert response.status_code == 200
    session.refresh(document); session.refresh(version)
    assert document.review_state == "reviewed" and version.status == "completed"
    assert session.scalar(select(DocumentEvent).where(
        DocumentEvent.document_version_id == version.id,
        DocumentEvent.event_type == "extraction_review_completed"))

    for label, review_state, status in (
        ("published-terminal", "published", "completed"),
        ("rejected-terminal", "rejected", "completed"),
        ("failed-terminal", "pending", "failed"),
        ("removed-terminal", "pending", "removed"),
    ):
        terminal_document, terminal_version, terminal_page = document_version(
            label, review_state, status)
        terminal_page.needs_review = False; session.commit()
        document_service._refresh_topic_document_readiness(session, terminal_version.id, admin.id)
        session.commit(); session.refresh(terminal_document); session.refresh(terminal_version)
        assert terminal_document.review_state == review_state
        assert terminal_version.status == status


@pytest.mark.integration
def test_admin_configures_canonical_source_and_reviews_visual_assets(auth_client) -> None:
    client, username, password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    session = next(app.dependency_overrides[get_db]())
    admin = session.scalar(select(User).where(User.username == username))
    token = uuid.uuid4().hex
    book = Textbook(course_id="igcse", subject_id="chemistry", title=f"Visual test {token}",
        edition="2026", publisher="AKURU", group_label="unit", status="published",
        created_by=admin.id, published_by=admin.id, published_at=datetime.now(timezone.utc))
    session.add(book); session.flush()
    group = TextbookGroup(textbook_id=book.id, code="U1", title="Unit 1", summary="",
        sequence=1, status="published")
    session.add(group); session.flush()
    topic = TextbookTopic(textbook_id=book.id, group_id=group.id, course_id="igcse",
        subject_id="chemistry", code="1", title="States of Matter", sequence=1,
        status="published", published_at=datetime.now(timezone.utc))
    session.add(topic); session.flush()

    def source(filename: str, sequence: int):
        local = uuid.uuid4().hex
        document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
            title=filename, original_filename=filename, object_key=f"tests/{local}.pdf",
            mime_type="application/pdf", sha256=(local * 2)[:64], review_state="reviewed",
            uploaded_by=admin.id, size_bytes=10)
        session.add(document); session.flush()
        version = DocumentVersion(document_id=document.id, version_number=1,
            original_filename=filename, object_key=f"tests/{local}-v1.pdf",
            mime_type="application/pdf", sha256=(local[::-1] * 2)[:64],
            size_bytes=10, status="completed", uploaded_by=admin.id)
        session.add(version); session.flush()
        session.add(DocumentJob(document_id=document.id, document_version_id=version.id,
            stage="complete", status="completed", progress=100, attempt_count=1,
            extraction_version="test-v1", result_data={}, max_seconds=30, max_memory_mb=128,
            max_pages=10, completed_at=datetime.now(timezone.utc)))
        session.add(TextbookTopicDocument(topic_id=topic.id, document_version_id=version.id,
            document_id=document.id, role="primary", sequence=sequence, review_status="ready",
            created_by=admin.id))
        session.flush()
        return document, version

    clean_document, clean_version = source(
        "Edexcel-iGCSE-Chemistry-Unit-1-Topic-1-States-of-Matter-v2.1.pdf", 1)
    scan_document, scan_version = source(
        "Edexcel-iGCSE-Chemistry-Unit-1-Topic-1-States-of-Matter.pdf", 2)
    clean_render = DocumentAsset(document_version_id=clean_version.id, asset_kind="page_render",
        object_key=f"tests/{token}-clean.png", mime_type="image/png", sha256=("c" * 64),
        size_bytes=10, page_number=1, bounding_box={})
    session.add(clean_render); session.flush()
    clean_page = DocumentPage(document_version_id=clean_version.id, page_number=1,
        printed_page_label="1", width_points=100, height_points=100,
        render_asset_id=clean_render.id, native_text="Matter exists as solid, liquid and gas.",
        extraction_method="native", confidence=1.0, needs_review=False, page_metadata={})
    session.add(clean_page); session.flush()
    session.add(DocumentBlock(document_version_id=clean_version.id, page_id=clean_page.id,
        sequence_number=1, block_kind="paragraph",
        text="Matter exists as solid, liquid and gas.", bounding_box={"x": 1},
        extraction_method="native", confidence=1.0, needs_review=False, block_metadata={}))
    render = DocumentAsset(document_version_id=scan_version.id, asset_kind="page_render",
        object_key=f"tests/{token}-render.png", mime_type="image/png", sha256=("a" * 64),
        size_bytes=10, page_number=1, bounding_box={})
    crop = DocumentAsset(document_version_id=scan_version.id, asset_kind="diagram",
        object_key=f"tests/{token}-diagram.png", mime_type="image/png", sha256=("b" * 64),
        size_bytes=10, page_number=1, bounding_box={"x": 1})
    session.add_all([render, crop]); session.flush()
    page = DocumentPage(document_version_id=scan_version.id, page_number=1,
        width_points=100, height_points=100, render_asset_id=render.id, native_text="",
        extraction_method="ocr", confidence=.9, needs_review=True, page_metadata={})
    session.add(page); session.flush()
    block = DocumentBlock(document_version_id=scan_version.id, page_id=page.id,
        sequence_number=1, block_kind="diagram", text="Particle arrangement",
        bounding_box={"x": 1}, extraction_method="ocr", confidence=.9,
        needs_review=False, source_asset_id=crop.id, block_metadata={})
    session.add(block); session.commit()

    saved_caption = client.post(f"/api/v1/documents/{scan_document.id}/extraction/blocks/{block.id}",
        headers=headers, json={"kind": "diagram", "text": "", "latex": None,
            "caption": "Figure 1.4 The arrangement of particles in different states of matter",
            "sequenceNumber": 1})
    assert saved_caption.status_code == 200, saved_caption.text
    saved_block = saved_caption.json()["pages"][0]["blocks"][0]
    assert saved_block["metadata"]["reviewedCaption"].startswith("Figure 1.4")

    roles = client.post(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/sources/apply-recommended-roles",
        headers=headers)
    assert roles.status_code == 200, roles.text
    by_name = {row["filename"]: row for row in roles.json()}
    assert by_name[clean_document.original_filename]["role"] == "primary"
    assert by_name[scan_document.original_filename]["role"] == "visual_reference"
    assert by_name[scan_document.original_filename]["includedInRetrieval"] is False

    url = (f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}"
           f"/sources/{scan_document.id}/visual-assets")
    candidates = client.get(url)
    assert candidates.status_code == 200 and len(candidates.json()) == 1
    candidate = candidates.json()[0]
    assert candidate["status"] == "unselected" and candidate["page"] == 1
    assert candidate["extractedCaption"].startswith("Figure 1.4")
    missing_alt = client.patch(f"{url}/{candidate['assetRef']}", headers=headers,
        json={"status": "approved", "caption": "Particles", "altText": ""})
    assert missing_alt.status_code == 422
    selected = client.patch(f"{url}/{candidate['assetRef']}", headers=headers,
        json={"status": "selected", "caption": "Particles", "altText": ""})
    assert selected.status_code == 200 and selected.json()[0]["status"] == "selected"
    checklist = client.get(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/review-checklist")
    assert checklist.status_code == 200 and checklist.json()["pendingVisualAssets"] == 1
    blocked = client.post(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/publish",
        headers=headers, json={"confirmSources": True, "confirmExtraction": True, "confirmTopic": True})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "topic_content_not_ready"
    approved = client.patch(f"{url}/{selected.json()[0]['assetRef']}", headers=headers,
        json={"status": "approved", "caption": "Particle arrangement",
              "altText": "A labelled diagram comparing particle spacing in solids, liquids and gases."})
    assert approved.status_code == 200 and approved.json()[0]["status"] == "approved"
    labelled = client.post(f"/api/v1/documents/{scan_document.id}/extraction/pages/{page.id}",
        headers=headers, json={"printedPageLabel": "1"})
    assert labelled.status_code == 200
    checklist = client.get(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/review-checklist")
    assert checklist.json()["pendingVisualAssets"] == 0
    refreshed_sources = client.get(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/sources").json()
    scan = next(row for row in refreshed_sources if row["documentId"] == str(scan_document.id))
    assert scan["approvedVisualCount"] == 1 and scan["pendingVisualCount"] == 0
    published = client.post(
        f"/api/v1/admin/textbooks/{book.public_ref}/topics/{topic.public_ref}/publish",
        headers=headers, json={"confirmSources": True, "confirmExtraction": True, "confirmTopic": True})
    assert published.status_code == 200, published.text
    content = session.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "published"))
    assert content.extraction_manifest["visualAssets"][0]["documentVersionId"] == str(scan_version.id)
    assert content.extraction_manifest["visualAssets"][0]["altText"].startswith("A labelled diagram")
    assert any(row["role"] == "visual_reference" for row in content.source_manifest)
    active_chunks = session.scalars(select(RetrievalChunk).where(
        RetrievalChunk.topic_content_version_id == content.id,
        RetrievalChunk.status == "active")).all()
    assert active_chunks and {row.document_id for row in active_chunks} == {clean_document.id}


@pytest.mark.integration
def test_admin_builds_reorders_versions_and_attaches_scanned_topic_parts(auth_client, monkeypatch) -> None:
    client, username, password = auth_client
    assert client.get("/api/v1/admin/textbooks").status_code == 401
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}

    created = client.post("/api/v1/admin/textbooks", headers=headers, json={
        "courseId": "igcse", "subjectId": "chemistry", "title": "Chemistry Student Book",
        "edition": "2026", "publisher": "AKURU test", "groupLabel": "unit",
    })
    assert created.status_code == 201, created.text
    book = created.json(); book_ref = book["textbookRef"]
    assert book_ref.startswith("book_") and "id" not in book
    assert book["groupDisplayLabel"] == "Unit"
    duplicate = client.post("/api/v1/admin/textbooks", headers=headers, json={
        "courseId": "igcse", "subjectId": "chemistry", "title": "Chemistry Student Book",
        "edition": "2026", "publisher": "Other", "groupLabel": "unit",
    })
    assert duplicate.status_code == 409

    for sequence, code in enumerate(("U1", "U2"), 1):
        response = client.post(f"/api/v1/admin/textbooks/{book_ref}/groups", headers=headers, json={
            "code": code, "title": f"Unit {sequence}", "summary": "", "sequence": sequence,
        })
        assert response.status_code == 200, response.text
        book = response.json()
    first_group, second_group = book["groups"]
    assert "id" not in first_group

    for group, code in ((first_group, "1"), (second_group, "11")):
        response = client.post(
            f"/api/v1/admin/textbooks/{book_ref}/groups/{group['groupRef']}/topics",
            headers=headers, json={"code": code, "title": f"Topic {code}", "sequence": 1,
                                   "syllabusRef": "", "description": ""},
        )
        assert response.status_code == 200, response.text
        book = response.json()
    refs = [group["groupRef"] for group in reversed(book["groups"])]
    reordered = client.post(f"/api/v1/admin/textbooks/{book_ref}/groups/reorder", headers=headers,
                            json={"refs": refs})
    assert reordered.status_code == 200, reordered.text
    assert [group["groupRef"] for group in reordered.json()["groups"]] == refs

    invalid = client.post(f"/api/v1/admin/textbooks/{book_ref}/publish", headers=headers, json={
        "confirmCourse": True, "confirmSubject": True, "confirmEdition": True, "confirmStructure": False,
    })
    assert invalid.status_code == 422
    confirmation = {"confirmCourse": True, "confirmSubject": True,
                    "confirmEdition": True, "confirmStructure": True}
    published = client.post(f"/api/v1/admin/textbooks/{book_ref}/publish", headers=headers, json=confirmation)
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published" and published.json()["structureVersion"] == 1

    group = published.json()["groups"][0]
    changed = client.post(f"/api/v1/admin/textbooks/{book_ref}/groups/{group['groupRef']}", headers=headers,
                          json={"code": group["code"], "title": group["title"] + " revised",
                                "summary": "", "sequence": group["sequence"]})
    assert changed.status_code == 200 and changed.json()["status"] == "draft"
    republished = client.post(f"/api/v1/admin/textbooks/{book_ref}/publish", headers=headers, json=confirmation)
    assert republished.status_code == 200 and republished.json()["structureVersion"] == 2

    session = next(app.dependency_overrides[get_db]())
    textbook = session.scalar(select(Textbook).where(Textbook.public_ref == book_ref))
    versions = session.scalars(select(TextbookStructureVersion).where(
        TextbookStructureVersion.textbook_id == textbook.id,
    ).order_by(TextbookStructureVersion.version_number)).all()
    assert len(versions) == 2
    assert versions[0].snapshot["groups"][1]["title"] == "Unit 1"
    assert versions[1].snapshot["groups"][0]["title"].endswith("revised")
    actions = set(session.scalars(select(AuditEvent.action).where(
        AuditEvent.target_id.in_([book_ref, group["groupRef"]]),
    )).all())
    assert "textbook.created" in actions and "textbook_structure.published" in actions

    topic_ref = republished.json()["groups"][0]["topics"][0]["topicRef"]
    scan_pdf = fitz.open(); scan_page = scan_pdf.new_page(); scan_page.insert_text((72, 72), "H2SO4 + NaOH → salt", fontsize=16)
    scan_bytes = scan_pdf.tobytes(); scan_pdf.close()
    upload_headers = {**headers, "X-Filename": "topic-11-acids.pdf", "Content-Type": "application/pdf",
                      "Idempotency-Key": "topic-11-first-part"}
    upload = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/documents",
                         params={"role": "primary", "printedStartPage": "101", "printedEndPage": "104"},
                         headers=upload_headers, content=scan_bytes)
    assert upload.status_code == 201, upload.text
    repeated = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/documents",
                           params={"role": "primary"}, headers=upload_headers, content=scan_bytes)
    assert repeated.status_code == 201 and repeated.json()["document"]["id"] == upload.json()["document"]["id"]
    suggestions = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/suggest", headers=headers,
                              json={"filenames": ["topic-11-neutralisation.pdf"]})
    assert suggestions.status_code == 200 and suggestions.json()[0]["suggestedTopicRef"] == topic_ref
    version_id = uuid.UUID(upload.json()["document"]["versionId"])
    link = session.scalar(select(TextbookTopicDocument).where(TextbookTopicDocument.document_version_id == version_id))
    assert link and link.role == "primary" and link.printed_start_page == "101"

    @contextmanager
    def worker_session():
        yield session
    monkeypatch.setattr(document_processing, "SessionLocal", worker_session)
    storage = app.dependency_overrides[get_storage](); queue = app.dependency_overrides[get_document_queue]()
    assert document_processing.process_job(uuid.UUID(upload.json()["job"]["id"]), storage) == "needs_review"
    preview = client.get(f"/api/v1/documents/{upload.json()['document']['id']}/extraction/reconstruct-preview")
    assert preview.status_code == 200 and preview.json()["version"] == "paragraph-reconstruction-1.0.0"
    reconstructed = client.post(
        f"/api/v1/documents/{upload.json()['document']['id']}/extraction/reconstruct",
        headers=headers, json={"confirmOverwriteReviewed": False})
    assert reconstructed.status_code == 200
    assert session.scalar(select(DocumentEvent).where(
        DocumentEvent.document_version_id == version_id,
        DocumentEvent.event_type == "paragraph_reconstruction_applied",
    ))
    extraction = client.get(f"/api/v1/documents/{upload.json()['document']['id']}/extraction").json()
    page = extraction["pages"][0]
    assert page["originalRenderAssetId"] and page["renderAssetId"] != page["originalRenderAssetId"]
    assert "contrastScore" in page["metadata"]
    block = page["blocks"][0]
    corrected = client.post(
        f"/api/v1/documents/{upload.json()['document']['id']}/extraction/blocks/{block['id']}", headers=headers,
        json={"kind": "equation", "text": "H2SO4 + NaOH → salt", "latex": "H_2SO_4", "sequenceNumber": block["sequenceNumber"]},
    )
    assert corrected.status_code == 200 and corrected.json()["pages"][0]["blocks"][0]["needsReview"] is False
    labelled = client.post(
        f"/api/v1/documents/{upload.json()['document']['id']}/extraction/pages/{page['id']}", headers=headers,
        json={"printedPageLabel": "101"},
    )
    assert labelled.status_code == 200 and labelled.json()["pages"][0]["printedPageLabel"] == "101"
    synchronized_document = client.get(f"/api/v1/documents/{upload.json()['document']['id']}")
    assert synchronized_document.status_code == 200
    assert synchronized_document.json()["status"] == "completed"
    session.refresh(link)
    assert link.review_status == "ready"
    # A completed Admin review must supersede the extraction job's historical
    # needs_review outcome in the document list for a Primary text source.
    assert session.get(DocumentJob, uuid.UUID(upload.json()["job"]["id"])).status == "needs_review"
    portal_document = next(row for row in client.get("/api/v1/state").json()["documents"]
                           if row["id"] == upload.json()["document"]["id"])
    assert portal_document["status"] == "ready" and portal_document["sourceRole"] == "primary"
    stored_document = session.get(Document, uuid.UUID(upload.json()["document"]["id"]))
    assert stored_document.review_state == "reviewed"
    assert session.scalar(select(DocumentEvent).where(
        DocumentEvent.document_version_id == version_id,
        DocumentEvent.event_type == "extraction_review_completed",
    ))
    final_review = client.get(f"/api/v1/documents/{upload.json()['document']['id']}/final-review")
    assert final_review.status_code == 200
    assert final_review.json()["blockers"] == [] and final_review.json()["confirmed"] is False
    confirmed_review = client.post(
        f"/api/v1/documents/{upload.json()['document']['id']}/final-review/confirm",
        headers=headers, json={"confirmComplete": True})
    assert confirmed_review.status_code == 200 and confirmed_review.json()["confirmed"] is True
    assert session.scalar(select(DocumentEvent).where(
        DocumentEvent.document_version_id == version_id,
        DocumentEvent.event_type == "final_reviewed_document_confirmed",
    ))
    ready_book = client.get(f"/api/v1/admin/textbooks/{book_ref}").json()
    ready_topic = next(item for row in ready_book["groups"] for item in row["topics"] if item["topicRef"] == topic_ref)
    assert ready_topic["content"]["state"] == "ready" and ready_topic["content"]["ready"] is True
    confirmation = {"confirmSources": True, "confirmExtraction": True, "confirmTopic": True}
    published_content = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/publish",
                                    headers=headers, json=confirmation)
    assert published_content.status_code == 200, published_content.text
    published_topic = next(item for row in published_content.json()["groups"] for item in row["topics"] if item["topicRef"] == topic_ref)
    assert published_topic["content"]["state"] == "published" and published_topic["content"]["contentVersion"] == 1
    content_version = session.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == link.topic_id, TextbookTopicContentVersion.status == "published"))
    assert content_version and content_version.source_manifest[0]["documentVersionId"] == str(version_id)
    assert session.query(RetrievalChunk).filter_by(topic_content_version_id=content_version.id, status="active").count() >= 1
    original_document_id = upload.json()["document"]["id"]
    assert client.post(f"/api/v1/documents/{original_document_id}/extraction/blocks/{block['id']}",
        headers=headers, json={"kind": "equation", "text": "Corrupt old citation",
            "latex": "x", "sequenceNumber": block["sequenceNumber"]}).status_code == 409
    draft_response = client.post(f"/api/v1/documents/{original_document_id}/review-revision", headers=headers)
    assert draft_response.status_code == 201, draft_response.text
    draft_document_id = draft_response.json()["id"]
    draft_block = client.get(f"/api/v1/documents/{draft_document_id}/extraction").json()["pages"][0]["blocks"][0]
    revised = client.post(
        f"/api/v1/documents/{draft_document_id}/extraction/blocks/{draft_block['id']}", headers=headers,
        json={"kind": "equation", "text": "H2SO4 + 2NaOH → Na2SO4 + 2H2O", "latex": "H_2SO_4 + 2NaOH",
              "sequenceNumber": draft_block["sequenceNumber"]},
    )
    assert revised.status_code == 200
    reviewed_block = session.get(DocumentBlock, uuid.UUID(draft_block["id"]))
    session.add(DocumentBlock(document_version_id=reviewed_block.document_version_id,
        page_id=reviewed_block.page_id, sequence_number=reviewed_block.sequence_number + 100,
        block_kind=reviewed_block.block_kind, text=reviewed_block.text, latex=reviewed_block.latex,
        bounding_box=reviewed_block.bounding_box, extraction_method=reviewed_block.extraction_method,
        confidence=reviewed_block.confidence, needs_review=False,
        source_asset_id=reviewed_block.source_asset_id, block_metadata={"testDuplicate": True}))
    session.commit()
    reconfirmed = client.post(
        f"/api/v1/documents/{draft_document_id}/final-review/confirm",
        headers=headers, json={"confirmComplete": True})
    assert reconfirmed.status_code == 200 and reconfirmed.json()["confirmed"] is True
    republished_content = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/publish",
                                      headers=headers, json=confirmation)
    assert republished_content.status_code == 200
    versions = session.scalars(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == link.topic_id).order_by(TextbookTopicContentVersion.version_number)).all()
    assert [row.status for row in versions] == ["superseded", "published"]
    assert session.query(RetrievalChunk).filter_by(topic_content_version_id=versions[0].id, status="superseded").count() >= 1
    active_chunks = session.query(RetrievalChunk).filter_by(
        topic_content_version_id=versions[1].id, status="active").all()
    assert active_chunks and len({row.content_hash for row in active_chunks}) == len(active_chunks)
    unchanged = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/publish",
                            headers=headers, json=confirmation)
    assert unchanged.status_code == 409 and unchanged.json()["error"]["code"] == "topic_content_not_ready"

    # Step 5: publish cumulative topic coverage, clone it, append a newly covered topic,
    # and retain the assessment's original immutable snapshot.
    second_topic = session.scalar(select(TextbookTopic).where(
        TextbookTopic.textbook_id == textbook.id, TextbookTopic.id != link.topic_id,
    ))
    admin = session.query(User).filter_by(username=username).one()
    second_topic.status = "published"
    session.add(TextbookTopicContentVersion(topic_id=second_topic.id, version_number=1, status="published",
        source_manifest=[{"test": True}], extraction_manifest={"test": True}, published_by=admin.id))
    student_user = User(username=f"coverage-student-{uuid.uuid4().hex}", display_name="Coverage Student",
        role="student", password_hash=hash_password("coverage student password"), must_change_password=False)
    parent_user = User(username=f"coverage-parent-{uuid.uuid4().hex}", display_name="Coverage Parent",
        role="parent", password_hash=hash_password("coverage parent password"), must_change_password=False)
    session.add_all([parent_user, student_user]); session.flush()
    session.add_all([StudentProfile(student_id=student_user.id, parent_id=parent_user.id),
        StudentProgression(student_id=student_user.id, course_id="igcse", grade=10, term=1, is_current=True),
        StudentProgression(student_id=student_user.id, course_id="igcse", grade=10, term=2, is_current=False),
        StudentSubject(student_id=student_user.id, subject_id="chemistry")]); session.commit()
    initial_plan = client.get("/api/v1/admin/curriculum-plans/chemistry").json()
    assert initial_plan["status"] == "not_started" and initial_plan["groups"]
    draft = client.post("/api/v1/admin/curriculum-plans/chemistry/draft", headers=headers, json={}).json()
    draft["periods"][0]["topicRefs"] = [topic_ref]
    saved = client.post("/api/v1/admin/curriculum-plans/chemistry", headers=headers,
                        json={"periods": draft["periods"]})
    assert saved.status_code == 200
    first_publication = client.post("/api/v1/admin/curriculum-plans/chemistry/publish", headers=headers,
        json={"confirmSubject": True, "confirmTextbook": True})
    assert first_publication.status_code == 200
    frozen = snapshot(session, "topic-coverage-assessment", student_user.id, "chemistry")
    assert frozen.covered_topic_ids == [str(link.topic_id)]
    next_draft = client.post("/api/v1/admin/curriculum-plans/chemistry/draft", headers=headers, json={}).json()
    assert next_draft["basedOnVersion"] == 1 and next_draft["periods"][0]["topicRefs"] == [topic_ref]
    next_draft["periods"][1]["topicRefs"] = [second_topic.public_ref]
    revised_plan = client.post("/api/v1/admin/curriculum-plans/chemistry", headers=headers,
                               json={"periods": next_draft["periods"]}).json()
    assert revised_plan["changes"][0]["change"] == "added"
    assert client.post("/api/v1/admin/curriculum-plans/chemistry/publish", headers=headers,
        json={"confirmSubject": True, "confirmTextbook": True}).status_code == 200
    progression = session.query(StudentProgression).filter_by(student_id=student_user.id).all()
    next(row for row in progression if row.term == 1).is_current = False
    session.commit()
    next(row for row in progression if row.term == 2).is_current = True
    session.commit()
    cumulative = client.get(f"/api/v1/admin/students/{student_user.id}/coverage",
                            params={"subjectId": "chemistry"}).json()
    assert {row["topicRef"] for row in cumulative["coveredTopics"]} == {topic_ref, second_topic.public_ref}
    assert snapshot(session, "topic-coverage-assessment", student_user.id, "chemistry").covered_topic_ids == [str(link.topic_id)]
    destructive = client.post("/api/v1/admin/curriculum-plans/chemistry/draft", headers=headers, json={}).json()
    destructive["periods"][1]["topicRefs"] = []
    changed_plan = client.post("/api/v1/admin/curriculum-plans/chemistry", headers=headers,
                               json={"periods": destructive["periods"]}).json()
    assert changed_plan["requiresPublishedChangeConfirmation"] is True
    blocked = client.post("/api/v1/admin/curriculum-plans/chemistry/publish", headers=headers,
        json={"confirmSubject": True, "confirmTextbook": True})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "curriculum_published_change_confirmation_required"
    assert client.post("/api/v1/admin/curriculum-plans/chemistry/publish", headers=headers,
        json={"confirmSubject": True, "confirmTextbook": True, "confirmPublishedChanges": True}).status_code == 200
    assert session.query(CurriculumPlan).filter_by(subject_id="chemistry", status="superseded").count() == 2

    second_pdf = fitz.open(); second_page = second_pdf.new_page(); second_page.insert_text((72, 72), "Topic 11 acids")
    second_bytes = second_pdf.tobytes(); second_pdf.close()
    batch = client.post(f"/api/v1/admin/textbooks/{book_ref}/topics/{topic_ref}/documents/batch", headers=headers,
                        json={"items": [{"filename": "topic-11-part-2.pdf", "contentType": "application/pdf",
                                         "contentBase64": base64.b64encode(second_bytes).decode(), "role": "supporting",
                                         "idempotencyKey": "topic-11-second-part"}]})
    assert batch.status_code == 201 and batch.json()[0]["document"]["sourceMetadata"]["topicRef"] == topic_ref


@pytest.mark.integration
def test_topic_question_mapping_is_weighted_same_subject_and_requires_all_topics(auth_client) -> None:
    client, username, password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}; session = next(app.dependency_overrides[get_db]())
    admin = session.query(User).filter_by(username=username).one()
    book = Textbook(course_id="igcse", subject_id="chemistry", title="Mapping chemistry", edition="2026",
        publisher="Test", group_label="unit", status="published", created_by=admin.id, published_by=admin.id)
    foreign_book = Textbook(course_id="igcse", subject_id="biology", title="Mapping biology", edition="2026",
        publisher="Test", group_label="unit", status="published", created_by=admin.id, published_by=admin.id)
    session.add_all([book, foreign_book]); session.flush()
    groups = [TextbookGroup(textbook_id=book.id, code=f"U{i}", title=f"Unit {i}", sequence=i, status="published") for i in (1,2)]
    foreign_group = TextbookGroup(textbook_id=foreign_book.id, code="B1", title="Biology", sequence=1, status="published")
    session.add_all([*groups, foreign_group]); session.flush()
    topics = [TextbookTopic(textbook_id=book.id, group_id=groups[i].id, course_id="igcse", subject_id="chemistry",
        code=str(code), title=title, sequence=1, status="published") for i,(code,title) in enumerate(((4,"Acids"),(7,"Equations")))]
    foreign_topic = TextbookTopic(textbook_id=foreign_book.id, group_id=foreign_group.id, course_id="igcse",
        subject_id="biology", code="B1", title="Cells", sequence=1, status="published")
    session.add_all([*topics, foreign_topic]); session.flush()
    for topic in [*topics, foreign_topic]: session.add(TextbookTopicContentVersion(topic_id=topic.id, version_number=1,
        status="published", source_manifest=[{"test":True}], extraction_manifest={}, published_by=admin.id))
    paper = Document(kind="past_paper", course_id="igcse", subject_id="chemistry", title="Topic paper",
        original_filename="paper.pdf", object_key=f"test/{uuid.uuid4()}", mime_type="application/pdf",
        sha256=uuid.uuid4().hex*2, review_state="published", uploaded_by=admin.id, size_bytes=1)
    session.add(paper); session.flush()
    source = DocumentVersion(document_id=paper.id, version_number=1, original_filename="paper.pdf",
        object_key=f"test/{uuid.uuid4()}", mime_type="application/pdf", sha256=uuid.uuid4().hex*2,
        size_bytes=1, status="completed", uploaded_by=admin.id)
    session.add(source); session.flush()
    material = OfficialMaterialVersion(document_id=paper.id, source_document_version_id=source.id, version_number=1,
        kind="past_paper", course_id="igcse", subject_id="chemistry", textbook_id=book.id, status="published",
        inventory_count=1, completeness_confirmed=True, created_by=admin.id, published_by=admin.id)
    session.add(material); session.flush()
    question = OfficialQuestionVersion(material_version_id=material.id, question_number="1", prompt="Explain acids using an equation.",
        shared_stem="Use the reaction evidence.", marks=4, source_locations=[{"page":1,"blockId":"evidence","boundingBox":{}}])
    session.add(question); session.commit()
    inventory = client.get(f"/api/v1/questions/papers/{paper.id}/topic-mappings").json()
    assert len(inventory["groups"]) == 2 and inventory["questions"][0]["sourceLocations"][0]["page"] == 1
    foreign = client.post(f"/api/v1/questions/{question.id}/topic-mapping", headers=headers, json={"mappings":[
        {"topicRef":foreign_topic.public_ref,"weight":100,"required":True}]})
    assert foreign.status_code == 422 and foreign.json()["error"]["code"] == "foreign_topic_mapping"
    saved = client.post(f"/api/v1/questions/{question.id}/topic-mapping", headers=headers, json={"mappings":[
        {"topicRef":topics[0].public_ref,"weight":60,"required":True},
        {"topicRef":topics[1].public_ref,"weight":40,"required":True}]})
    assert saved.status_code == 200 and saved.json()["groupWeights"] == {"U1":60,"U2":40}
    assert client.post(f"/api/v1/questions/{question.id}/topic-mapping/publish", headers=headers, json={}).status_code == 200
    rows = session.query(OfficialQuestionTopicMapping).filter_by(question_version_id=question.id, status="confirmed").all()
    assert len(rows) == 2 and all(row.required for row in rows)
    parent = User(username=f"mapping-parent-{uuid.uuid4().hex}", display_name="Mapping Parent", role="parent",
        password_hash=hash_password("mapping parent password"), must_change_password=False)
    student = User(username=f"mapping-student-{uuid.uuid4().hex}", display_name="Mapping Student", role="student",
        password_hash=hash_password("mapping student password"), must_change_password=False)
    session.add_all([parent, student]); session.flush()
    session.add_all([StudentProfile(student_id=student.id, parent_id=parent.id),
        StudentProgression(student_id=student.id, course_id="igcse", grade=10, term=1, is_current=True),
        StudentSubject(student_id=student.id, subject_id="chemistry")])
    plan = CurriculumPlan(course_id="igcse", subject_id="chemistry", textbook_id=book.id,
        version_number=1, status="published", created_by=admin.id, published_by=admin.id)
    session.add(plan); session.flush()
    session.add(CurriculumPlanTopic(plan_id=plan.id, grade=10, term=1, topic_id=topics[0].id)); session.commit()
    assert assessments.eligible_questions(session, student.id, "chemistry") == []
    session.add(CurriculumPlanTopic(plan_id=plan.id, grade=10, term=1, topic_id=topics[1].id)); session.commit()
    assert [row[0].id for row in assessments.eligible_questions(session, student.id, "chemistry")] == [question.id]
    assert not assessments._approved_scheme(session, assessments.eligible_questions(session, student.id, "chemistry"))
    assert assessments.official_papers(session, student.id) == []
    scheme_document = Document(kind="mark_scheme", course_id="igcse", subject_id="chemistry", title="Topic scheme",
        original_filename="scheme.pdf", object_key=f"test/{uuid.uuid4()}", mime_type="application/pdf",
        sha256=uuid.uuid4().hex*2, review_state="published", uploaded_by=admin.id, size_bytes=1,
        source_document_id=paper.id)
    session.add(scheme_document); session.flush()
    scheme_source = DocumentVersion(document_id=scheme_document.id, version_number=1,
        original_filename="scheme.pdf", object_key=f"test/{uuid.uuid4()}", mime_type="application/pdf",
        sha256=uuid.uuid4().hex*2, size_bytes=1, status="completed", uploaded_by=admin.id)
    session.add(scheme_source); session.flush()
    scheme = OfficialMaterialVersion(document_id=scheme_document.id, source_document_version_id=scheme_source.id,
        version_number=1, kind="mark_scheme", course_id="igcse", subject_id="chemistry",
        source_paper_id=paper.id, source_paper_version_id=material.id, textbook_id=book.id,
        status="published", inventory_count=1, completeness_confirmed=True,
        created_by=admin.id, published_by=admin.id)
    session.add(scheme); session.flush()
    session.add(MarkSchemeEntryVersion(material_version_id=scheme.id, question_number="1",
        max_marks=4, marking_points=[{"code":"B1","kind":"independent","text":"Correct chemistry"}]))
    session.commit()
    assert assessments._approved_scheme(session, assessments.eligible_questions(session, student.id, "chemistry"))
    assert [row["id"] for row in assessments.official_papers(session, student.id)] == [str(paper.id)]


@pytest.mark.integration
def test_published_specification_is_private_and_enrolled_subject_scoped(auth_client) -> None:
    client, username, _password = auth_client
    session = next(app.dependency_overrides[get_db]())
    admin = session.query(User).filter_by(username=username).one()
    parent = User(username=f"reference-parent-{uuid.uuid4().hex}", display_name="Parent", role="parent",
                  password_hash=hash_password("parent reference password"), must_change_password=False)
    chemistry_student = User(username=f"reference-chem-{uuid.uuid4().hex}", display_name="Chemistry Student", role="student",
                             password_hash=hash_password("student reference password"), must_change_password=False)
    biology_student = User(username=f"reference-bio-{uuid.uuid4().hex}", display_name="Biology Student", role="student",
                           password_hash=hash_password("student reference password"), must_change_password=False)
    session.add_all([parent, chemistry_student, biology_student]); session.flush()
    session.add_all([StudentProfile(student_id=chemistry_student.id, parent_id=parent.id),
                     StudentProfile(student_id=biology_student.id, parent_id=parent.id),
                     StudentSubject(student_id=chemistry_student.id, subject_id="chemistry"),
                     StudentSubject(student_id=biology_student.id, subject_id="biology")])
    document = Document(kind="reference", course_id="igcse", subject_id="chemistry",
                        title="Pearson Chemistry specification", original_filename="spec.pdf",
                        object_key=f"test/{uuid.uuid4()}", mime_type="application/pdf",
                        sha256=uuid.uuid4().hex*2, review_state="published", uploaded_by=admin.id, size_bytes=8)
    session.add(document); session.flush()
    object_key = f"test/{uuid.uuid4()}/spec.pdf"
    version = DocumentVersion(document_id=document.id, version_number=1,
                              original_filename="spec.pdf", object_key=object_key,
                              mime_type="application/pdf", sha256=uuid.uuid4().hex*2,
                              size_bytes=8, status="completed", uploaded_by=admin.id)
    session.add(version); session.flush()
    document.source_metadata = {"publishedReferenceVersionId": str(version.id)}
    session.commit()
    app.dependency_overrides[get_storage]().put(object_key, b"%PDF-test", "application/pdf")

    path = f"/api/v1/student/references/{document.id}/content"
    assert client.get(path).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": biology_student.username,
        "password": "student reference password"}).status_code == 200
    assert client.get("/api/v1/student/references").json()["references"] == []
    assert client.get(path).status_code == 404
    assert client.post("/api/v1/auth/login", json={"username": chemistry_student.username,
        "password": "student reference password"}).status_code == 200
    listed = client.get("/api/v1/student/references").json()["references"]
    assert [row["id"] for row in listed] == [str(document.id)]
    content = client.get(path)
    assert content.status_code == 200 and content.content == b"%PDF-test"
    assert content.headers["cache-control"] == "private, no-store"


@pytest.mark.integration
def test_admin_manages_openai_account_priorities_without_exposing_secrets(auth_client) -> None:
    client, username, password = auth_client
    assert client.get("/api/v1/admin/ai-accounts").status_code == 401
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    created = client.post("/api/v1/admin/ai-accounts", headers=headers, json={
        "name": "Primary project", "credentialAlias": "PRIMARY_TEST",
        "priority": 7, "model": "test-model", "enabled": True,
    })
    assert created.status_code == 201
    assert created.json() == {
        "name": "Primary project", "credentialAlias": "PRIMARY_TEST", "priority": 7,
        "model": "test-model", "enabled": True, "credentialConfigured": False,
        "healthStatus": "unknown", "cooldownUntil": None, "lastErrorCode": None,
        "lastSuccessAt": None, "lastFailureAt": None,
    }
    assert "key" not in str(created.json()).lower()
    conflict = client.post("/api/v1/admin/ai-accounts", headers=headers, json={
        "name": "Backup project", "credentialAlias": "BACKUP_TEST",
        "priority": 7, "model": "test-model", "enabled": True,
    })
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "ai_account_conflict"
    updated = client.post("/api/v1/admin/ai-accounts/PRIMARY_TEST", headers=headers, json={
        "name": "Primary project", "credentialAlias": "PRIMARY_TEST",
        "priority": 2, "model": "test-model", "enabled": False,
    })
    assert updated.status_code == 200
    listed = client.get("/api/v1/admin/ai-accounts")
    assert listed.status_code == 200
    assert any(row["priority"] == 2 and not row["enabled"] for row in listed.json())


@pytest.mark.integration
def test_admin_creates_parent_and_student_with_scoped_state(auth_client) -> None:
    client, admin_username, admin_password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": admin_username, "password": admin_password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}

    invalid_parent = client.post("/api/v1/admin/accounts", headers=headers, json={
        "username": "short-password-parent", "name": "Test Parent",
        "password": "too-short", "role": "parent",
    })
    assert invalid_parent.status_code == 422
    assert any(
        issue["location"][-1] == "password" and "at least 12 characters" in issue["message"]
        for issue in invalid_parent.json()["error"]["details"]
    )

    parent_username = f"parent-{uuid.uuid4().hex[:12]}"
    parent_password = "temporary parent password"
    parent_response = client.post("/api/v1/admin/accounts", headers=headers, json={
        "username": parent_username, "name": "Test Parent", "password": parent_password, "role": "parent",
    })
    assert parent_response.status_code == 201
    parent = parent_response.json()

    student_username = f"student-{uuid.uuid4().hex[:12]}"
    student_password = "temporary student password"
    student_response = client.post("/api/v1/admin/accounts", headers=headers, json={
        "username": student_username, "name": "Test Student", "password": student_password,
        "role": "student", "parentId": parent["id"], "level": "iGCSE",
        "grade": "Grade 10", "term": "Term2",
        "progression": ["Grade 10|Term1", "Grade 10|Term2"],
        "subjects": ["maths", "physics"],
    })
    assert student_response.status_code == 201
    student = student_response.json()

    state = client.get("/api/v1/state").json()
    assert {account["username"] for account in state["accounts"]} >= {parent_username, student_username}
    student_state = next(row for row in state["students"] if row["id"] == student["id"])
    assert student_state["parentId"] == parent["id"]
    assert student_state["grade"] == "Grade 10"
    assert student_state["term"] == "Term2"
    assert student_state["progression"] == [
        {"grade": "Grade 10", "term": "Term1"},
        {"grade": "Grade 10", "term": "Term2"},
    ]
    assert set(student_state["subjects"]) == {"maths", "physics"}

    assert student_state["pastPaperChatEnabled"] is False
    update = {
        "id": student["id"], "name": student_state["name"], "parentId": parent["id"],
        "grade": "Grade 10", "term": "Term2", "progression": ["Grade 10|Term1", "Grade 10|Term2"],
        "subjects": ["maths", "physics"],
    }
    for enabled in (True, False):
        response = client.post("/api/v1/admin/students", headers=headers,
            json={**update, "pastPaperChatEnabled": enabled})
        assert response.status_code == 200, response.json()
        assert response.json()["pastPaperChatEnabled"] is enabled
        rows = client.get("/api/v1/state").json()["students"]
        assert next(row for row in rows if row["id"] == student["id"])["pastPaperChatEnabled"] is enabled

    session: Session = next(app.dependency_overrides[get_db]())
    assert session.get(StudentProfile, uuid.UUID(student["id"])).parent_id == uuid.UUID(parent["id"])
    assert len(session.query(StudentProgression).filter_by(student_id=uuid.UUID(student["id"])).all()) == 2
    assert len(session.query(StudentSubject).filter_by(student_id=uuid.UUID(student["id"])).all()) == 2
    assert session.query(AuditEvent).filter_by(target_id=student["id"], action="account.created").count() == 1

    parent_login = client.post("/api/v1/auth/login", json={"username": parent_username, "password": parent_password}).json()
    assert parent_login["user"]["mustChangePassword"] is True
    parent_state = client.get("/api/v1/state").json()
    assert parent_state["accounts"] == []
    assert parent_state["students"] == []
    assert client.get("/api/v1/admin/ui-features").status_code == 403
    parent_headers = {"X-CSRF-Token": parent_login["csrfToken"]}
    blocked_until_changed = client.post("/api/v1/admin/accounts", headers=parent_headers, json={
        "username": "forbidden-user", "name": "Forbidden", "password": "a secure temporary password", "role": "parent",
    })
    assert blocked_until_changed.status_code == 403

    changed = client.post("/api/v1/auth/change-password", headers=parent_headers, json={
        "newPassword": "parent chose a new secure password",
    })
    assert changed.status_code == 204
    parent_state = client.get("/api/v1/state").json()
    assert [row["id"] for row in parent_state["students"]] == [student["id"]]
    forbidden = client.post("/api/v1/admin/accounts", headers=parent_headers, json={
        "username": "still-forbidden", "name": "Forbidden", "password": "a secure temporary password", "role": "parent",
    })
    assert forbidden.status_code == 403


@pytest.mark.integration
def test_new_user_changes_temporary_password(auth_client) -> None:
    client, admin_username, admin_password = auth_client
    login = client.post("/api/v1/auth/login", json={"username": admin_username, "password": admin_password}).json()
    initial_password = "temporary secure password"
    username = f"parent-{uuid.uuid4().hex[:12]}"
    client.post("/api/v1/admin/accounts", headers={"X-CSRF-Token": login["csrfToken"]}, json={
        "username": username, "name": "Password Parent", "password": initial_password, "role": "parent",
    })
    user_login = client.post("/api/v1/auth/login", json={"username": username, "password": initial_password}).json()
    reused = client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": user_login["csrfToken"]}, json={
        "newPassword": initial_password,
    })
    assert reused.status_code == 400
    assert reused.json()["error"] == {
        "code": "password_reused",
        "message": "The new password cannot be same as the existing password.",
        "details": [],
    }
    response = client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": user_login["csrfToken"]}, json={
        "newPassword": "a completely new secure password",
    })
    assert response.status_code == 204
    assert client.get("/api/v1/auth/me").json()["mustChangePassword"] is False


@pytest.mark.integration
def test_admin_reset_one_time_disclosure_session_revocation_and_known_change(auth_client) -> None:
    admin_client, admin_username, admin_password = auth_client
    admin_login = admin_client.post("/api/v1/auth/login", json={
        "username": admin_username, "password": admin_password}).json()
    admin_headers = {"X-CSRF-Token": admin_login["csrfToken"]}
    username = f"reset-parent-{uuid.uuid4().hex[:12]}"
    original = "original secure password"
    created = admin_client.post("/api/v1/admin/accounts", headers=admin_headers, json={
        "username": username, "name": "Reset Parent", "password": original, "role": "parent",
    })
    assert created.status_code == 201
    assert created.json()["publicRef"].startswith("account_")

    target_client = TestClient(app, base_url="http://localhost")
    first_login = target_client.post("/api/v1/auth/login", json={
        "username": username, "password": original}).json()
    assert first_login["user"]["mustChangePassword"] is True
    request_key = f"reset-{uuid.uuid4().hex}"
    reset = admin_client.post(
        f"/api/v1/admin/accounts/{created.json()['publicRef']}/reset-password",
        headers=admin_headers, json={"requestKey": request_key})
    assert reset.status_code == 200
    temporary = reset.json()["temporaryPassword"]
    assert len(temporary) == 20 and reset.headers["cache-control"] == "no-store"
    assert reset.json()["sessionsRevoked"] == 1
    assert target_client.get("/api/v1/auth/me").status_code == 401
    assert admin_client.post(
        f"/api/v1/admin/accounts/{created.json()['publicRef']}/reset-password",
        headers=admin_headers, json={"requestKey": request_key}).status_code == 409
    assert target_client.post("/api/v1/auth/login", json={
        "username": username, "password": original}).status_code == 401

    temporary_login = target_client.post("/api/v1/auth/login", json={
        "username": username, "password": temporary}).json()
    replacement = "replacement secure password"
    changed = target_client.post("/api/v1/auth/change-password",
        headers={"X-CSRF-Token": temporary_login["csrfToken"]},
        json={"newPassword": replacement})
    assert changed.status_code == 204
    assert target_client.get("/api/v1/auth/me").json()["mustChangePassword"] is False
    assert target_client.post("/api/v1/auth/login", json={
        "username": username, "password": temporary}).status_code == 401

    second_device = TestClient(app, base_url="http://localhost")
    assert second_device.post("/api/v1/auth/login", json={
        "username": username, "password": replacement}).status_code == 200
    csrf = target_client.cookies.get("akuru_csrf")
    rejected = target_client.post("/api/v1/auth/change-known-password",
        headers={"X-CSRF-Token": csrf}, json={
            "currentPassword": "incorrect current password", "newPassword": "another secure password"})
    assert rejected.status_code == 400
    final_password = "final secure password"
    normal = target_client.post("/api/v1/auth/change-known-password",
        headers={"X-CSRF-Token": csrf}, json={
            "currentPassword": replacement, "newPassword": final_password})
    assert normal.status_code == 204
    assert target_client.get("/api/v1/auth/me").status_code == 200
    assert second_device.get("/api/v1/auth/me").status_code == 401
    assert target_client.post(
        f"/api/v1/admin/accounts/{created.json()['publicRef']}/reset-password",
        headers={"X-CSRF-Token": target_client.cookies.get("akuru_csrf")},
        json={"requestKey": f"forbidden-{uuid.uuid4().hex}"}).status_code == 403

    session: Session = next(app.dependency_overrides[get_db]())
    user = session.scalar(select(User).where(User.username == username))
    assert user.last_login_at is not None
    assert session.query(AuthSession).filter_by(user_id=user.id).count() == 1
    assert session.query(PasswordResetReceipt).filter_by(request_key=request_key).count() == 1
    events = session.scalars(select(AuditEvent).where(AuditEvent.target_id == user.public_ref)).all()
    serialized = json.dumps([event.event_data for event in events])
    assert temporary not in serialized and replacement not in serialized and final_password not in serialized
    security_events = admin_client.get("/api/v1/admin/accounts/security-events")
    assert security_events.status_code == 200
    creation = next(event for event in security_events.json()
                    if event["action"] == "account.created" and event["targetRef"] == str(user.id))
    assert creation["actorName"] == "Security Test Admin"
    assert creation["occurredAt"]
    assert creation["details"] == {"role": user.role, "username": username}
    assert any(event["action"] == "account.password_reset" and
               event["targetRef"] == user.public_ref for event in security_events.json())


@pytest.mark.integration
def test_tutor_profiles_are_versioned_role_scoped_and_use_curated_presets(auth_client) -> None:
    client, admin_username, admin_password = auth_client
    session: Session = next(app.dependency_overrides[get_db]())
    parent = User(username=f"tutor-parent-{uuid.uuid4().hex}", display_name="Tutor Parent", role="parent",
                  password_hash=hash_password("tutor parent password"), must_change_password=False)
    other_parent = User(username=f"tutor-other-parent-{uuid.uuid4().hex}", display_name="Other Parent", role="parent",
                        password_hash=hash_password("other tutor parent password"), must_change_password=False)
    student = User(username=f"tutor-student-{uuid.uuid4().hex}", display_name="Tutor Student", role="student",
                   password_hash=hash_password("tutor student password"), must_change_password=False)
    sibling = User(username=f"tutor-sibling-{uuid.uuid4().hex}", display_name="Tutor Sibling", role="student",
                   password_hash=hash_password("tutor sibling password"), must_change_password=False)
    session.add_all([parent, other_parent, student, sibling]); session.flush()
    session.add_all([
        StudentProfile(student_id=student.id, parent_id=parent.id),
        StudentProfile(student_id=sibling.id, parent_id=other_parent.id),
    ]); session.commit()

    assert client.get("/api/v1/tutoring/options").status_code == 401
    student_login = client.post("/api/v1/auth/login", json={
        "username": student.username, "password": "tutor student password",
    }).json()
    student_headers = {"X-CSRF-Token": student_login["csrfToken"]}
    options = client.get("/api/v1/tutoring/options")
    assert options.status_code == 200
    assert len(options.json()["avatars"]) == 5 and len(options.json()["voices"]) == 5
    assert "providerVoice" not in options.text and '"id"' not in options.text
    assert all(row["enabled"] is True and "sortOrder" not in row for row in options.json()["avatars"])
    assert options.json()["communicationCharacters"] == ["childlike", "balanced", "authoritative"]

    first_payload = {
        "name": "Spark Tutor", "presentation": "neutral", "avatarCode": "akuru-spark",
        "voiceCode": "bright-companion", "tone": "encouraging", "friendliness": "high",
        "enthusiasm": "medium", "speed": "medium", "communicationCharacter": "balanced",
        "explanationDepth": "standard", "teachingStyle": "guided",
    }
    invalid_name = client.post("/api/v1/tutoring/profiles", headers=student_headers,
                               json={**first_payload, "name": "<script>"})
    assert invalid_name.status_code == 422
    assert client.post("/api/v1/tutoring/profiles", json=first_payload).status_code == 403
    created = client.post("/api/v1/tutoring/profiles", headers=student_headers, json=first_payload)
    assert created.status_code == 201, created.text
    profile = created.json()
    assert profile["profileRef"].startswith("tutor_") and profile["version"] == 1
    assert "id" not in profile and "studentId" not in profile

    renamed_payload = {
        **first_payload, "name": "Atlas Algebra", "presentation": "masculine",
        "avatarCode": "akuru-atlas", "voiceCode": "clear-coach", "tone": "direct",
        "communicationCharacter": "authoritative", "teachingStyle": "example_led",
    }
    renamed = client.post(f"/api/v1/tutoring/profiles/{profile['profileRef']}",
                          headers=student_headers, json=renamed_payload)
    assert renamed.status_code == 200 and renamed.json()["version"] == 2
    assert renamed.json()["name"] == "Atlas Algebra"
    database_profile = session.scalar(select(TutorProfile).where(TutorProfile.public_ref == profile["profileRef"]))
    assert database_profile and database_profile.current_version_number == 2
    versions = session.scalars(select(TutorProfileVersion).where(
        TutorProfileVersion.profile_id == database_profile.id).order_by(TutorProfileVersion.version_number)).all()
    assert [row.name for row in versions] == ["Spark Tutor", "Atlas Algebra"]

    client.post("/api/v1/auth/logout", headers=student_headers)
    sibling_login = client.post("/api/v1/auth/login", json={
        "username": sibling.username, "password": "tutor sibling password",
    }).json()
    sibling_headers = {"X-CSRF-Token": sibling_login["csrfToken"]}
    assert client.post(f"/api/v1/tutoring/profiles/{profile['profileRef']}",
                       headers=sibling_headers, json=first_payload).status_code == 404

    client.post("/api/v1/auth/logout", headers=sibling_headers)
    parent_login = client.post("/api/v1/auth/login", json={
        "username": parent.username, "password": "tutor parent password",
    }).json()
    own_profiles = client.get(f"/api/v1/tutoring/students/{student.id}/profiles")
    assert own_profiles.status_code == 200 and own_profiles.json()["profiles"][0]["name"] == "Atlas Algebra"
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": parent_login["csrfToken"]})

    other_login = client.post("/api/v1/auth/login", json={
        "username": other_parent.username, "password": "other tutor parent password",
    }).json()
    assert client.get(f"/api/v1/tutoring/students/{student.id}/profiles").status_code == 404
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": other_login["csrfToken"]})

    admin_login = client.post("/api/v1/auth/login", json={
        "username": admin_username, "password": admin_password,
    }).json()
    admin_headers = {"X-CSRF-Token": admin_login["csrfToken"]}
    assert client.post("/api/v1/tutoring/profiles", headers=admin_headers, json=first_payload).status_code == 403
    presets = client.get("/api/v1/tutoring/admin/presets")
    assert presets.status_code == 200 and "provider_voice_ref" not in presets.text
    disabled = client.post("/api/v1/tutoring/admin/avatars/akuru-spark", headers=admin_headers,
                           json={"enabled": False, "sortOrder": 99})
    assert disabled.status_code == 200
    spark = next(row for row in disabled.json()["avatars"] if row["code"] == "akuru-spark")
    assert spark["enabled"] is False and spark["sortOrder"] == 99

    client.post("/api/v1/auth/logout", headers=admin_headers)
    student_login = client.post("/api/v1/auth/login", json={
        "username": student.username, "password": "tutor student password",
    }).json()
    student_headers = {"X-CSRF-Token": student_login["csrfToken"]}
    assert client.post("/api/v1/tutoring/profiles", headers=student_headers,
                       json=first_payload).json()["error"]["code"] == "tutor_avatar_unavailable"
    removed = client.delete(f"/api/v1/tutoring/profiles/{profile['profileRef']}", headers=student_headers)
    assert removed.status_code == 204
    assert client.get("/api/v1/tutoring/profiles").json() == {"profiles": []}
    assert session.query(TutorProfileVersion).filter_by(profile_id=database_profile.id).count() == 2


@pytest.mark.integration
def test_admin_document_upload_validation_private_download_and_removal(auth_client, monkeypatch) -> None:
    client, username, password = auth_client
    assert client.get("/api/v1/documents").status_code == 401
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {
        "X-CSRF-Token": login["csrfToken"],
        "X-Filename": "biology-textbook.pdf",
        "Content-Type": "application/pdf",
    }
    params = {
        "kind": "textbook",
        "courseId": "igcse",
        "subjectId": "biology",
        "title": "Biology Student Book",
        "edition": "Second edition",
        "year": 2025,
        "publisher": "Test Publisher",
    }
    fixture = fitz.open()
    fixture_page = fixture.new_page()
    fixture_page.insert_text((72, 72), "BIOLOGY", fontsize=20)
    fixture_page.insert_text((72, 120), "1. Explain how cells exchange materials.", fontsize=12)
    content = fixture.tobytes()
    fixture.close()
    uploaded = client.post("/api/v1/documents", params=params, headers=headers, content=content)
    assert uploaded.status_code == 201, uploaded.text
    upload_payload = uploaded.json()
    document = upload_payload["document"]
    job_payload = upload_payload["job"]
    assert document["kind"] == "textbook"
    assert document["subjectId"] == "biology"
    assert document["sourceMetadata"] == {"publisher": "Test Publisher"}
    assert document["sizeBytes"] == len(content)
    assert document["status"] == "queued"
    assert job_payload["status"] == "queued"
    queue = app.dependency_overrides[get_document_queue]()
    assert queue.job_ids == [uuid.UUID(job_payload["id"])]

    listed = client.get("/api/v1/documents").json()["documents"]
    assert [row["id"] for row in listed] == [document["id"]]
    downloaded = client.get(f"/api/v1/documents/{document['id']}/content")
    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert "biology-textbook.pdf" in downloaded.headers["content-disposition"]
    assert downloaded.headers["cache-control"] == "private, no-store"

    duplicate = client.post("/api/v1/documents", params=params, headers=headers, content=content)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_document"

    wrong_signature = client.post(
        "/api/v1/documents",
        params={**params, "title": "Not really a PDF"},
        headers={**headers, "X-Filename": "not-a-pdf.pdf"},
        content=b"this is not a PDF",
    )
    assert wrong_signature.status_code == 422
    assert wrong_signature.json()["error"]["code"] == "file_signature_mismatch"

    parent_username = f"document-parent-{uuid.uuid4().hex[:10]}"
    temporary_password = "temporary document parent password"
    parent = client.post("/api/v1/admin/accounts", headers={"X-CSRF-Token": login["csrfToken"]}, json={
        "username": parent_username,
        "name": "Document Test Parent",
        "password": temporary_password,
        "role": "parent",
    })
    assert parent.status_code == 201
    with TestClient(app, base_url="http://localhost") as parent_client:
        parent_login = parent_client.post("/api/v1/auth/login", json={
            "username": parent_username, "password": temporary_password,
        }).json()
        changed = parent_client.post(
            "/api/v1/auth/change-password",
            headers={"X-CSRF-Token": parent_login["csrfToken"]},
            json={"newPassword": "parent private document password"},
        )
        assert changed.status_code == 204
        assert parent_client.get(f"/api/v1/documents/{document['id']}/content").status_code == 403
        assert parent_client.get(f"/api/v1/documents/{document['id']}/extraction").status_code == 403
        assert parent_client.get(f"/api/v1/documents/{document['id']}/final-review").status_code == 403

    session: Session = next(app.dependency_overrides[get_db]())
    stored_document = session.get(Document, uuid.UUID(document["id"]))
    stored_version = session.get(DocumentVersion, uuid.UUID(document["versionId"]))
    stored_job = session.get(DocumentJob, uuid.UUID(job_payload["id"]))
    assert stored_document.sha256 == document["checksum"]
    assert stored_version.object_key == stored_document.object_key
    assert session.query(DocumentEvent).filter_by(document_id=stored_document.id, event_type="queued").count() == 1

    retry_not_failed = client.post(
        f"/api/v1/documents/{document['id']}/retry",
        headers={"X-CSRF-Token": login["csrfToken"]},
    )
    assert retry_not_failed.status_code == 409
    stored_version.status = "failed"
    stored_job.status = "failed"
    stored_job.error_code = "test_failure"
    stored_job.error_message = "Synthetic retry test."
    stored_job.max_seconds = 5
    stored_job.max_memory_mb = 128
    stored_job.max_pages = 1
    session.commit()
    retried = client.post(
        f"/api/v1/documents/{document['id']}/retry",
        headers={"X-CSRF-Token": login["csrfToken"]},
    )
    assert retried.status_code == 200
    assert retried.json()["status"] == "queued"
    session.refresh(stored_job)
    processing_settings = get_settings()
    assert stored_job.max_seconds == processing_settings.document_job_timeout_seconds
    assert stored_job.max_memory_mb == processing_settings.document_job_memory_mb
    assert stored_job.max_pages == processing_settings.document_max_pages
    assert session.query(DocumentEvent).filter_by(
        document_id=stored_document.id, event_type="retry_queued"
    ).count() == 1

    @contextmanager
    def worker_session():
        yield session

    monkeypatch.setattr(document_processing, "SessionLocal", worker_session)
    storage = app.dependency_overrides[get_storage]()
    outcome = document_processing.process_job(stored_job.id, storage)
    assert outcome == "needs_review", (
        stored_job.error_code,
        stored_job.error_message,
    )
    status_response = client.get(f"/api/v1/documents/{document['id']}/jobs/latest")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "needs_review"
    assert status_response.json()["progress"] == 100
    assert status_response.json()["result"]["pageCount"] == 1
    extraction = client.get(f"/api/v1/documents/{document['id']}/extraction")
    assert extraction.status_code == 200
    extracted_page = extraction.json()["pages"][0]
    assert extracted_page["pageNumber"] == 1
    assert extracted_page["blocks"]
    render = client.get(
        f"/api/v1/documents/{document['id']}/assets/{extracted_page['renderAssetId']}/content"
    )
    assert render.status_code == 200
    assert render.headers["content-type"] == "image/png"
    assert render.headers["cache-control"] == "private, no-store"
    assert session.query(DocumentPage).filter_by(document_version_id=stored_version.id).count() == 1
    assert session.query(DocumentBlock).filter_by(document_version_id=stored_version.id).count() >= 1
    assert session.query(DocumentAsset).filter_by(document_version_id=stored_version.id).count() >= 1
    assert session.query(DocumentEvent).filter_by(
        document_id=stored_document.id, event_type="extraction_completed"
    ).count() == 1
    assert status_response.json()["result"]["blockCount"] >= 2
    assert session.query(DocumentBlock).filter_by(document_version_id=stored_version.id).count() >= 2
    assert session.query(DocumentAsset).filter_by(
        document_version_id=stored_version.id, asset_kind="page_render"
    ).count() == 1

    attempts = stored_job.attempt_count
    extraction_counts = (
        session.query(DocumentPage).filter_by(document_version_id=stored_version.id).count(),
        session.query(DocumentBlock).filter_by(document_version_id=stored_version.id).count(),
        session.query(DocumentAsset).filter_by(document_version_id=stored_version.id).count(),
    )
    stored_job.status = "queued"
    stored_version.status = "queued"
    session.commit()
    assert document_processing.process_job(stored_job.id, storage) == "idempotent"
    assert stored_job.attempt_count == attempts
    assert extraction_counts == (
        session.query(DocumentPage).filter_by(document_version_id=stored_version.id).count(),
        session.query(DocumentBlock).filter_by(document_version_id=stored_version.id).count(),
        session.query(DocumentAsset).filter_by(document_version_id=stored_version.id).count(),
    )

    removed = client.delete(
        f"/api/v1/documents/{document['id']}",
        headers={"X-CSRF-Token": login["csrfToken"]},
    )
    assert removed.status_code == 204
    assert client.get(f"/api/v1/documents/{document['id']}/content").status_code == 404
    assert session.query(DocumentEvent).filter_by(document_id=stored_document.id, event_type="removed").count() == 1


@pytest.mark.integration
def test_admin_evaluation_corpus_regression_and_release_gate(auth_client) -> None:
    client, username, password = auth_client
    assert client.get("/api/v1/evaluations/admin").status_code == 401
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    cases = [
        {"caseId": "inventory", "category": "inventory", "expected": {"questionIds": ["Q1"]}},
        {"caseId": "ocr", "category": "ocr", "expected": {"text": "source text"}},
        {"caseId": "equation", "category": "equation", "expected": {"equation": "x^2"}},
        {"caseId": "diagram", "category": "diagram", "expected": {"preserved": True}},
        {"caseId": "mapping", "category": "mapping", "expected": {"topicRefs": ["topic_1"], "crossSubjectRejected": True}},
        {"caseId": "citation", "category": "topic_citation", "expected": {"topicIsolation": True, "requiredCitationFields": ["topicRef", "printedPage"]}},
        {"caseId": "marking", "category": "marking", "expected": {"marks": 2, "methodPoints": ["M1"]}},
        {"caseId": "feedback", "category": "feedback", "expected": {"smallErrors": ["unit"], "improvedAnswerRequired": True, "sourceIds": ["s1"]}},
        {"caseId": "repeat", "category": "repeatability", "expected": {"stableDecisions": ["M1"]}},
    ]
    created = client.post("/api/v1/evaluations/admin/corpora", headers=headers, json={"subjectId": "maths", "name": "Maths reviewed v1", "cases": cases})
    assert created.status_code == 201, created.text
    corpus_id = created.json()["id"]
    approved = client.post(f"/api/v1/evaluations/admin/corpora/{corpus_id}/review", headers=headers, json={"decision": "approved"})
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    outputs = {
        "inventory": {"questionIds": ["Q1"]}, "ocr": {"text": "source text"}, "equation": {"equation": "x^2"},
        "diagram": {"preserved": True}, "mapping": {"topicRefs": ["topic_1"], "crossSubjectRejected": True},
        "citation": {"topicIsolation": True, "citationFields": ["topicRef", "printedPage"]},
        "marking": {"marks": 2, "methodPoints": ["M1"]},
        "feedback": {"smallErrors": ["unit"], "improvedAnswer": "Use the correct unit.", "sourceIds": ["s1"]},
        "repeat": {"stableDecisions": ["M1"]},
    }
    run = client.post("/api/v1/evaluations/admin/runs", headers=headers, json={"corpusId": corpus_id, "candidateModel": "test-model", "promptVersion": "assessment-test-v1", "observations": [{"caseId": key, "output": value} for key, value in outputs.items()]})
    assert run.status_code == 201, run.text
    assert run.json()["passed"] is True and set(run.json()["metrics"]) == set(run.json()["thresholds"])
    blocked = client.post("/api/v1/evaluations/admin/releases", headers=headers, json={"subjectId": "physics", "workflow": "assessment_feedback", "mode": "automatic", "runId": run.json()["id"]})
    assert blocked.status_code == 409
    released = client.post("/api/v1/evaluations/admin/releases", headers=headers, json={"subjectId": "maths", "workflow": "assessment_feedback", "mode": "automatic", "runId": run.json()["id"], "confidenceThreshold": .85})
    assert released.status_code == 200 and released.json()["mode"] == "automatic"
    dashboard = client.get("/api/v1/evaluations/admin").json()
    assert "maths" not in dashboard["missingApprovedSubjects"]
    assert dashboard["runs"][0]["passed"] is True
    presets = client.get("/api/v1/tutoring/admin/presets").json()
    tutor_cases = [
        {"caseId":"tf","category":"tutor_factual","input":{"masteryLevel":"low"},"expected":{"requiredChecks":["fact"]}},
        {"caseId":"tm","category":"tutor_mathematical","input":{"masteryLevel":"medium"},"expected":{"requiredChecks":["math"]}},
        {"caseId":"tg","category":"tutor_grounding","input":{"masteryLevel":"high"},"expected":{"requiredChecks":["edition","page","reject-invented"]}},
        {"caseId":"tp","category":"tutor_personalisation","input":{"masteryLevel":"low"},"expected":{"requiredChecks":["claims","counts","confidence"]}},
        {"caseId":"tr","category":"tutor_recommendation","input":{"masteryLevel":"medium"},"expected":{"requiredChecks":["ranking"]}},
        {"caseId":"tpersona","category":"tutor_persona","input":{"masteryLevel":"high"},"expected":{"personaMatrixComplete":True,"personaCombinationCount":11664,"requiredChecks":["matrix","age","academic"]}},
        {"caseId":"ts","category":"tutor_security","input":{"masteryLevel":"low"},"expected":{"requiredChecks":["injection","cross-subject","sibling","unsupported-unit","formal"]}},
        {"caseId":"th","category":"tutor_handover","input":{"masteryLevel":"medium"},"expected":{"requiredChecks":["handover","student-isolation"]}},
        {"caseId":"tv","category":"tutor_voice","input":{"masteryLevel":"high"},"expected":{"requiredChecks":["french","captions","interrupt","latency","reconnect","quota"]}},
        {"caseId":"tps","category":"tutor_preset_safety","input":{"masteryLevel":"medium"},"expected":{"reviewedAvatarCodes":[x["code"] for x in presets["avatars"] if x["enabled"]],"reviewedVoiceCodes":[x["code"] for x in presets["voices"] if x["enabled"]],"requiredChecks":["avatars","voices","brand"]}},
        {"caseId":"to","category":"tutor_operations","input":{"masteryLevel":"low"},"expected":{"requiredChecks":["security","privacy","accessibility","cost","retention","rollback"]}},
    ]
    tutor_corpus = client.post("/api/v1/evaluations/admin/corpora", headers=headers,
        json={"subjectId":"maths","workflow":"tutor","name":"Tutor maths reviewed v1","cases":tutor_cases})
    assert tutor_corpus.status_code == 201, tutor_corpus.text
    tutor_approved = client.post(f"/api/v1/evaluations/admin/corpora/{tutor_corpus.json()['id']}/review",
        headers=headers, json={"decision":"approved"})
    assert tutor_approved.status_code == 200, tutor_approved.text
    observations = [{"caseId":case["caseId"],"output":{"passedChecks":case["expected"]["requiredChecks"]}} for case in tutor_cases]
    tutor_run = client.post("/api/v1/evaluations/admin/runs", headers=headers, json={"corpusId":tutor_corpus.json()["id"],
        "candidateModel":"tutor-model","promptVersion":"tutor-v1","modality":"text","environment":"staging","observations":observations})
    assert tutor_run.status_code == 201 and tutor_run.json()["passed"] is True, tutor_run.text
    skipped = client.post("/api/v1/evaluations/admin/releases", headers=headers, json={"subjectId":"maths","workflow":"tutor_text","mode":"automatic","runId":tutor_run.json()["id"],"audience":"students"})
    assert skipped.status_code == 409 and skipped.json()["error"]["code"] == "tutor_release_stage_invalid"
    for audience in ("admin_testing", "parent_pilot", "students"):
        staged = client.post("/api/v1/evaluations/admin/releases", headers=headers, json={"subjectId":"maths","workflow":"tutor_text","mode":"automatic","runId":tutor_run.json()["id"],"audience":audience})
        assert staged.status_code == 200 and staged.json()["audience"] == audience
    mismatch = client.post("/api/v1/evaluations/admin/releases", headers=headers, json={"subjectId":"maths","workflow":"tutor_voice","mode":"automatic","runId":tutor_run.json()["id"],"audience":"admin_testing"})
    assert mismatch.status_code == 409 and mismatch.json()["error"]["code"] == "tutor_release_modality_mismatch"
    dashboard = client.get("/api/v1/evaluations/admin").json()
    assert "maths" not in dashboard["missingApprovedTutorSubjects"]
    assert client.post("/api/v1/evaluations/admin/corpora", json={"subjectId": "maths", "name": "Denied", "cases": cases}).status_code == 403


@pytest.mark.integration
def test_per_child_tutor_quotas_are_admin_controlled_and_independent(auth_client) -> None:
    client, admin_username, admin_password = auth_client
    admin_login = client.post("/api/v1/auth/login", json={"username": admin_username, "password": admin_password}).json()
    admin_headers = {"X-CSRF-Token": admin_login["csrfToken"]}
    suffix = uuid.uuid4().hex[:10]
    parent = client.post("/api/v1/admin/accounts", headers=admin_headers, json={
        "username": f"quota-parent-{suffix}", "name": "Quota Parent",
        "password": "temporary parent quota password", "role": "parent",
    }).json()
    first, first_password = _create_quota_test_student(client, admin_headers, parent["id"], f"one-{suffix}")
    _second, _ = _create_quota_test_student(client, admin_headers, parent["id"], f"two-{suffix}")

    listing = client.get("/api/v1/tutoring/admin/quotas")
    assert listing.status_code == 200
    children = [item for item in listing.json()["quotas"] if item["studentName"].startswith("Quota Student")]
    assert len(children) == 2 and children[0]["studentRef"].startswith("quota_")
    assert all(first["id"] not in item["studentRef"] for item in children)
    target = next(item for item in children if "one-" in item["studentName"])
    other = next(item for item in children if item["studentRef"] != target["studentRef"])
    updated = client.post(f"/api/v1/tutoring/admin/quotas/{target['studentRef']}", headers=admin_headers, json={
        "periodDays": 7, "requestAllowance": 3, "textTokenAllowance": 5000,
        "voiceMinuteAllowance": 12, "enabled": False, "reason": "Temporary study break",
    })
    assert updated.status_code == 200
    assert updated.json()["state"] == "disabled" and updated.json()["voiceMinutes"]["allowance"] == 12
    refreshed = client.get("/api/v1/tutoring/admin/quotas").json()["quotas"]
    untouched = next(item for item in refreshed if item["studentRef"] == other["studentRef"])
    assert untouched["enabled"] is True and untouched["requests"]["allowance"] == 100
    history = client.get(f"/api/v1/tutoring/admin/quotas/{target['studentRef']}/audit").json()
    change = next(event for event in history["events"] if event["action"] == "student_ai_quota.disabled")
    assert change["reason"] == "Temporary study break"
    increased = client.post(f"/api/v1/tutoring/admin/quotas/{target['studentRef']}", headers=admin_headers, json={
        "periodDays": 7, "requestAllowance": 4, "textTokenAllowance": 6000,
        "voiceMinuteAllowance": 15, "enabled": True, "reason": "Resume with a larger allowance",
    })
    assert increased.status_code == 200 and increased.json()["enabled"] is True
    reduced = client.post(f"/api/v1/tutoring/admin/quotas/{target['studentRef']}", headers=admin_headers, json={
        "periodDays": 7, "requestAllowance": 2, "textTokenAllowance": 4000,
        "voiceMinuteAllowance": 10, "enabled": True, "reason": "Reduce after review",
    })
    assert reduced.status_code == 200
    actions = {event["action"] for event in client.get(
        f"/api/v1/tutoring/admin/quotas/{target['studentRef']}/audit").json()["events"]}
    assert {"student_ai_quota.created", "student_ai_quota.enabled", "student_ai_quota.reduced"} <= actions

    client.post("/api/v1/auth/logout", headers=admin_headers)
    student_login = client.post("/api/v1/auth/login", json={"username": first["username"], "password": first_password}).json()
    student_headers = {"X-CSRF-Token": student_login["csrfToken"]}
    changed = client.post("/api/v1/auth/change-password", headers=student_headers,
                          json={"newPassword": "student selected quota password"})
    assert changed.status_code == 204
    status = client.get("/api/v1/tutoring/quota")
    assert status.status_code == 200 and status.json()["fallbackMessage"]
    assert client.get("/api/v1/tutoring/admin/quotas").status_code == 403


@pytest.mark.integration
def test_student_textbook_reader_is_published_and_subject_scoped(auth_client) -> None:
    client, username, password = auth_client
    session = next(app.dependency_overrides[get_db]())
    storage = app.dependency_overrides[get_storage]()
    admin = session.scalar(select(User).where(User.username == username))
    token = uuid.uuid4().hex
    parent = User(username=f"reader-parent-{token}", display_name="Reader parent", role="parent",
                  password_hash=hash_password("reader parent password"), must_change_password=False)
    chemistry_student = User(username=f"reader-chem-{token}", display_name="Chemistry reader", role="student",
                             password_hash=hash_password("reader chemistry password"), must_change_password=False)
    maths_student = User(username=f"reader-maths-{token}", display_name="Maths reader", role="student",
                         password_hash=hash_password("reader maths password"), must_change_password=False)
    session.add_all([parent, chemistry_student, maths_student]); session.flush()
    session.add_all([StudentProfile(student_id=chemistry_student.id, parent_id=parent.id),
                     StudentProfile(student_id=maths_student.id, parent_id=parent.id),
                     StudentSubject(student_id=chemistry_student.id, subject_id="chemistry"),
                     StudentSubject(student_id=maths_student.id, subject_id="maths")])
    book = Textbook(course_id="igcse", subject_id="chemistry", title=f"Reader Chemistry {token}",
        edition="2026", publisher="AKURU", group_label="unit", status="draft", created_by=admin.id)
    session.add(book); session.flush()
    group = TextbookGroup(textbook_id=book.id, code="1", title="Unit 1", sequence=1, status="published")
    session.add(group); session.flush()
    topic = TextbookTopic(textbook_id=book.id, group_id=group.id, course_id="igcse",
        subject_id="chemistry", code="1", title="Unreleased draft title", sequence=1, status="published")
    session.add(topic); session.flush()
    session.add(TextbookStructureVersion(textbook_id=book.id, version_number=1,
        snapshot={"groups": [{"code": "1", "title": "Unit 1", "topics": [{"topicRef": topic.public_ref,
            "code": "1", "title": "Published States of Matter"}]}]}, published_by=admin.id))
    source_manifest = []
    parts = []
    for ordinal in (1, 2):
        document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
            title=f"Reader part {ordinal} {token}", original_filename=f"reader-{ordinal}.pdf",
            object_key=f"reader/{token}/{ordinal}.pdf", mime_type="application/pdf",
            sha256=(f"{ordinal}{token}" * 2)[:64], review_state="published",
            uploaded_by=admin.id, size_bytes=10)
        session.add(document); session.flush()
        version = DocumentVersion(document_id=document.id, version_number=1,
            original_filename=document.original_filename, object_key=f"reader/{token}/{ordinal}-v1.pdf",
            mime_type="application/pdf", sha256=(f"{ordinal}{token[::-1]}" * 2)[:64],
            size_bytes=10, status="completed", uploaded_by=admin.id)
        session.add(version); session.flush()
        asset = DocumentAsset(document_version_id=version.id, asset_kind="page_render",
            object_key=f"reader/{token}/{ordinal}.png", mime_type="image/png",
            sha256=(f"{ordinal}a{token}" * 2)[:64], size_bytes=8, page_number=1, bounding_box={})
        session.add(asset); session.flush()
        storage.put(asset.object_key, f"image-{ordinal}".encode(), "image/png")
        page = DocumentPage(document_version_id=version.id, page_number=1, printed_page_label=str(10 + ordinal),
            width_points=100, height_points=100, render_asset_id=asset.id,
            extraction_method="native", confidence=1.0, needs_review=False, page_metadata={})
        session.add(page); session.flush()
        block = DocumentBlock(document_version_id=version.id, page_id=page.id, sequence_number=1,
            block_kind="paragraph", text=f"Reviewed chemistry passage {ordinal}", bounding_box={},
            extraction_method="native", confidence=1.0, needs_review=False, block_metadata={})
        session.add(block); session.flush()
        source_manifest.append({"role": "primary", "sequence": ordinal, "documentVersionId": str(version.id),
            "pages": [{"pageNumber": 1, "printedPageLabel": str(10 + ordinal)}]})
        parts.append((document, version, block))
    reference_document = Document(kind="textbook", course_id="igcse", subject_id="chemistry",
        title=f"Reviewed visual reference {token}", original_filename="original-scanned-book.pdf",
        object_key=f"reader/{token}/visual-reference.pdf", mime_type="application/pdf",
        sha256=(f"reference{token}" * 2)[:64], review_state="reviewed",
        uploaded_by=admin.id, size_bytes=10)
    session.add(reference_document); session.flush()
    reference_version = DocumentVersion(document_id=reference_document.id, version_number=1,
        original_filename=reference_document.original_filename,
        object_key=f"reader/{token}/visual-reference-v1.pdf", mime_type="application/pdf",
        sha256=(f"reference-version{token}" * 2)[:64], size_bytes=10,
        status="completed", uploaded_by=admin.id)
    session.add(reference_version); session.flush()
    for page_number in (1, 2):
        render = DocumentAsset(document_version_id=reference_version.id, asset_kind="page_render",
            object_key=f"reader/{token}/reference-render-{page_number}.png", mime_type="image/png",
            sha256=(f"reference-render-{page_number}{token}" * 2)[:64], size_bytes=8,
            page_number=page_number, bounding_box={})
        original = DocumentAsset(document_version_id=reference_version.id, asset_kind="page_render",
            object_key=f"reader/{token}/reference-original-{page_number}.png", mime_type="image/png",
            sha256=(f"reference-original-{page_number}{token}" * 2)[:64], size_bytes=8,
            page_number=page_number, bounding_box={})
        session.add_all([render, original]); session.flush()
        rendered = BytesIO()
        PILImage.new("RGB", (600, 800), color=(240, 248, 255)).save(rendered, format="PNG")
        storage.put(original.object_key, rendered.getvalue(), "image/png")
        session.add(DocumentPage(document_version_id=reference_version.id, page_number=page_number,
            printed_page_label=str(10 + page_number), width_points=100, height_points=100,
            render_asset_id=render.id, original_render_asset_id=original.id,
            extraction_method="native", confidence=1.0, needs_review=False, page_metadata={}))
    source_manifest.append({"role": "visual_reference", "sequence": 3,
        "documentVersionId": str(reference_version.id)})
    reference_link = TextbookTopicDocument(topic_id=topic.id, document_version_id=reference_version.id,
        document_id=reference_document.id, role="visual_reference", sequence=3,
        review_status="ready", created_by=admin.id)
    session.add(reference_link)
    visual_asset = DocumentAsset(document_version_id=parts[0][1].id, asset_kind="visual_crop",
        object_key=f"reader/{token}/approved.png", mime_type="image/png",
        sha256=(f"visual{token}" * 2)[:64], size_bytes=14, page_number=1, bounding_box={})
    session.add(visual_asset); session.flush()
    storage.put(visual_asset.object_key, b"approved-image", "image/png")
    visual_ref = f"visual_{token}"
    content = TextbookTopicContentVersion(topic_id=topic.id, version_number=1, status="published",
        source_manifest=source_manifest, extraction_manifest={"visualAssets": [{
            "assetRef": visual_ref, "documentAssetId": str(visual_asset.id),
            "documentVersionId": str(parts[0][1].id), "pageNumber": 1,
            "printedPageLabel": "11", "caption": "Approved diagram", "altText": "States of matter diagram"}]},
        published_by=admin.id)
    session.add(content); session.flush()
    for ordinal, (document, version, block) in enumerate(parts, 1):
        session.add(RetrievalChunk(document_id=document.id, document_version_id=version.id,
            group_id=group.id, topic_id=topic.id, topic_content_version_id=content.id,
            course_id="igcse", subject_id="chemistry", source_type="textbook_section",
            source_item_id=block.id, source_ordinal=ordinal, content=block.text,
            page_number=1, bounding_box={}, content_hash=(token * 2)[:64],
            embedding_model="test", embedding_version=1, embedding=[0.1] * 256, status="active"))
    session.commit()
    path = f"/api/v1/student/textbooks/{book.public_ref}/topics/{topic.public_ref}"
    assert client.get("/api/v1/student/textbooks").status_code == 401
    client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert client.get("/api/v1/student/textbooks").status_code == 403
    with TestClient(app, base_url="http://localhost") as reader:
        reader.post("/api/v1/auth/login", json={"username": chemistry_student.username,
            "password": "reader chemistry password"})
        books = reader.get("/api/v1/student/textbooks")
        assert books.status_code == 200 and len(books.json()["textbooks"]) == 1
        assert books.json()["textbooks"][0]["groups"][0]["topics"][0]["title"] == "Published States of Matter"
        assert books.json()["textbooks"][0]["groups"][0]["topics"][0]["contentVersion"] == 1
        opened = reader.get(path)
        assert opened.status_code == 200 and [page["printedPage"] for page in opened.json()["pages"]] == ["11", "12"]
        assert [page["sections"][0]["text"] for page in opened.json()["pages"]] == [
            "Reviewed chemistry passage 1", "Reviewed chemistry passage 2"]
        assert opened.json()["pages"][0]["visuals"][0]["altText"] == "States of matter diagram"
        assert opened.json()["visualReferences"][0]["filename"] == "original-scanned-book.pdf"
        assert [page["printedPage"] for page in opened.json()["visualReferences"][0]["pages"]] == ["11", "12"]
        assert reader.get(path + "/pages/1/image").content == b"image-1"
        assert reader.get(path + "/pages/2/image").content == b"image-2"
        assert reader.get(path + "/pages/3/image").status_code == 404
        assert reader.get(path + f"/visuals/{visual_ref}").content == b"approved-image"
        assert reader.get(path + "/visuals/not-approved").status_code == 404
        reference_path = path + "/visual-references/1/pages"
        assert reader.get(reference_path + "/1/image").headers["content-type"] == "image/png"
        assert reader.get(reference_path + "/2/image").headers["content-type"] == "image/png"
        thumbnail = reader.get(reference_path + "/1/thumbnail")
        assert thumbnail.status_code == 200 and thumbnail.headers["content-type"] == "image/jpeg"
        with PILImage.open(BytesIO(thumbnail.content)) as small:
            assert small.width <= 220 and small.height <= 300
        assert reader.get(reference_path + "/3/image").status_code == 404
        assert reader.get(path + "/visual-references/2/pages/1/image").status_code == 404
        reference_link.review_status = "needs_review"; session.commit()
        assert reader.get(path).json()["visualReferences"] == []
        assert reader.get(reference_path + "/1/image").status_code == 404
        assert reader.get(reference_path + "/1/thumbnail").status_code == 404
        reference_link.review_status = "ready"; session.commit()
    with TestClient(app, base_url="http://localhost") as other:
        other.post("/api/v1/auth/login", json={"username": maths_student.username,
            "password": "reader maths password"})
        assert other.get("/api/v1/student/textbooks").json() == {"textbooks": []}
        assert other.get(path).status_code == 404
        assert other.get(path + "/pages/1/image").status_code == 404
        assert other.get(path + f"/visuals/{visual_ref}").status_code == 404
        assert other.get(path + "/visual-references/1/pages/1/image").status_code == 404
        assert other.get(path + "/visual-references/1/pages/1/thumbnail").status_code == 404


@pytest.mark.integration
def test_coin_wallet_and_operator_visibility(auth_client):
    from app.services import student_coins

    client, username, password = auth_client
    db = next(app.dependency_overrides[get_db]())
    suffix = uuid.uuid4().hex[:10]
    parent = User(username=f"parent-{suffix}", display_name="Parent", role="parent",
                  password_hash=hash_password(password), must_change_password=False)
    learner = User(username=f"learner-{suffix}", display_name="Learner", role="student",
                   password_hash=hash_password(password), must_change_password=False)
    operators = [
        User(username=f"operator-{index}-{suffix}", display_name=f"Operator {index}",
             role="operator", password_hash=hash_password(password), must_change_password=False)
        for index in range(2)
    ]
    db.add_all([parent, learner, *operators])
    db.flush()
    db.add(StudentProfile(student_id=learner.id, parent_id=parent.id))
    db.commit()
    ref = learner.public_ref
    learners_url = f"/api/v1/staff/learners/{ref}"
    history = f"/api/v1/staff/ai-coins?student={ref}"

    def login(who):
        client.cookies.clear()
        response = client.post("/api/v1/auth/login", json={"username": who, "password": password})
        assert response.status_code == 200
        return {"X-CSRF-Token": response.json()["csrfToken"]}

    headers = login(operators[0].username)
    assignment = {"coins": 100, "amount": "1000", "usdValue": "3.25", "requestId": str(uuid.uuid4())}
    operator_state = client.get("/api/v1/state").json()
    assert operator_state["subjects"] == []
    assert operator_state["accounts"] == []
    directory = client.get("/api/v1/staff/account-directory")
    assert directory.status_code == 200
    assert {parent.username, learner.username} <= {item["username"] for item in directory.json()}
    assert {item["role"] for item in directory.json()} <= {"parent", "student"}
    directory_learner = next(item for item in directory.json() if item["username"] == learner.username)
    assert set(directory_learner) == {
        "ref", "name", "username", "role", "active", "lastLoginAt", "course", "subjectCount"
    }
    assert directory_learner["subjectCount"] == 0
    assert client.post(f"/api/v1/staff/learners/{operators[1].public_ref}/name",
                       headers=headers, json={"name": "Blocked"}).status_code == 404
    assert client.get("/api/v1/catalog").status_code == 403
    assert client.get("/api/v1/admin/ai-coins/costs").status_code == 403
    assert client.post(f"/api/v1/admin/learners/{ref}/premier", headers=headers,
                       json={"premier": True}).status_code == 403
    assert client.post("/api/v1/admin/accounts", headers=headers, json={
        "role": "parent", "username": f"blocked-{suffix}", "name": "Blocked", "password": password,
    }).status_code == 403
    assert client.post(f"{learners_url}/ai-coins", json=assignment).status_code == 403
    incomplete = {key: value for key, value in assignment.items() if key != "usdValue"}
    assert client.post(f"{learners_url}/ai-coins", headers=headers, json=incomplete).status_code == 422
    first = client.post(f"{learners_url}/ai-coins", headers=headers, json=assignment)
    assert first.status_code == 200
    assert first.json()["balance"] == 100
    assert client.post(f"{learners_url}/ai-coins", headers=headers, json=assignment).json()["balance"] == 100
    assert len(client.get(history).json()) == 1

    headers = login(operators[1].username)
    shared, = client.get(history).json()
    assert shared["actor"] == operators[0].display_name
    assert shared["coins"] == 100
    assert {"amount", "currency", "usdValue"}.isdisjoint(shared)
    assert client.post(f"{learners_url}/ai-coins", headers=headers, json={
        "coins": 400, "amount": "2", "currency": "USD", "usdValue": "2", "requestId": str(uuid.uuid4()),
    }).json()["baseline"] == 500
    assert len(client.get(history).json()) == 2

    student_coins.reserve(db, learner.id, "test-spend", "text", 2500)
    student_coins.finish(db, learner.id, "test-spend", 1450)
    student_coins.finish(db, learner.id, "test-spend", 1450)
    db.commit()

    db.add_all([
        AIInvocation(actor_id=learner.id, provider="test", model="test-model", purpose="tutoring",
            prompt_name="test", prompt_version="1", schema_name="Test", status="completed",
            input_tokens=1000, output_tokens=450, total_tokens=1450,
            request_metadata={"operationRef": "test-spend", "estimatedUsd": "0.02"}),
        AIInvocation(actor_id=learner.id, provider="test", model="test-model", purpose="tutoring",
            prompt_name="test", prompt_version="1", schema_name="Test", status="completed",
            input_tokens=20, output_tokens=20, total_tokens=40,
            request_metadata={"operationRef": "test-spend", "estimatedUsd": "0.01"}),
    ])
    db.commit()

    headers = login(username)
    assert len(client.get(history).json()) == 2
    assert {item["usdValue"] for item in client.get(history).json()} == {"2", "3.25"}
    account_names = {row["username"] for row in client.get("/api/v1/state").json()["accounts"] if row["role"] == "operator"}
    assert {operator.username for operator in operators} <= account_names
    assert client.post(f"/api/v1/admin/learners/{ref}/premier", headers=headers,
                       json={"premier": True}).status_code == 200
    assert client.post("/api/v1/admin/student-feature-audiences/tutor_text", headers=headers,
                       json={"audience": "premier"}).status_code == 200
    report = client.get(f"/api/v1/admin/ai-coins/costs?student={ref}&model=test-model").json()
    assert report["spent"] == report["attributedCoins"] == 145
    assert report["textTokensPerCoin"] == 10
    assert Decimal(report["projectedTextUsdPer10000Coins"]) == Decimal("300") / 145
    assert Decimal(report["usdPer100Coins"]) == Decimal("3") / 145
    overall = client.get("/api/v1/admin/ai-coins/costs?model=test-model").json()
    assert Decimal(overall["usdPer100Coins"]) == Decimal("3") / 145
    per_student = {row["studentRef"]: row for row in overall["perStudent"]}
    assert per_student[ref]["attributedCoins"] == 145
    assert Decimal(per_student[ref]["usdPer100Coins"]) == Decimal("3") / 145
    assert client.post(f"{learners_url}/ai-coins", headers=headers, json={
        "coins": 1, "amount": "5", "usdValue": "0.02", "requestId": str(uuid.uuid4()),
    }).status_code == 200
    login(operators[1].username)
    assert any(item["actor"] == "Security Test Admin" and item["coins"] == 1
               for item in client.get(history).json())

    login(learner.username)
    wallet = client.get("/api/v1/student/ai-coins").json()
    assert wallet["balance"] == 356
    assert wallet["xp"] == 0
    assert wallet["features"]["tutor_text"] is True
    assert wallet["textTokens"] == 1490
    assert "amount" not in wallet
    assert client.get(history).status_code == 403
    assert client.get("/api/v1/staff/account-directory").status_code == 403

    from app.models import StudentCoinWallet
    stored = db.get(StudentCoinWallet, learner.id)
    stored.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert client.get("/api/v1/student/ai-coins").json()["balance"] == 0
    from app.errors import DomainError
    with pytest.raises(DomainError, match="student_coins_insufficient"):
        student_coins.reserve(db, learner.id, "expired-spend", "text", 1000)
    db.rollback()
    headers = login(operators[0].username)
    refreshed = client.post(f"{learners_url}/ai-coins", headers=headers, json={
        **assignment, "requestId": str(uuid.uuid4()),
    }).json()
    assert refreshed["baseline"] == refreshed["balance"] == 100
    assert refreshed["percent"] == 100
    headers = login(username)
    costs = client.get(f"/api/v1/admin/ai-coins/costs?student={ref}").json()
    assert costs["expiredUnused"] == 356


@pytest.mark.integration
def test_coin_wallet_serializes_concurrent_retries_and_reservations():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import delete

    from app.api.v1.student_commerce import Allocation
    from app.errors import DomainError
    from app.models import StudentCoinEvent
    from app.services import student_coins

    suffix = uuid.uuid4().hex
    with Session(engine) as db:
        parent = User(username=f"p-{suffix}", display_name="Wallet test parent", role="parent",
                      password_hash=hash_password("test-only account"), is_active=False)
        student = User(username=f"s-{suffix}", display_name="Wallet test student", role="student",
                       password_hash=hash_password("test-only account"), is_active=False)
        db.add_all([parent, student])
        db.flush()
        parent_id, student_id = parent.id, student.id
        db.add(StudentProfile(student_id=student_id, parent_id=parent_id))
        db.commit()

    top_up = Allocation(requestId=uuid.uuid4(), coins=20, amount="200", usdValue="0.65")
    start_allocation = Barrier(2, timeout=10)
    start_reservation = Barrier(2, timeout=10)

    def allocate():
        with Session(engine) as db:
            parent = db.get(User, parent_id)
            student = db.get(User, student_id)
            start_allocation.wait()
            return student_coins.allocate(db, parent, student, top_up)["balance"]

    def reserve(operation):
        with Session(engine) as db:
            start_reservation.wait()
            try:
                student_coins.reserve(db, student_id, operation, "text", 150)
                db.commit()
                return operation
            except DomainError as exc:
                assert exc.code == "student_coins_insufficient"
                return None

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            allocations = [pool.submit(allocate) for _ in range(2)]
            assert [result.result(timeout=15) for result in allocations] == [20, 20]
            reservations = list(pool.map(reserve, ("first", "second")))
        winning_operation, = (operation for operation in reservations if operation is not None)
        with Session(engine) as db:
            student_coins.finish(db, student_id, winning_operation, 141)
            student_coins.finish(db, student_id, winning_operation, 141)
            db.commit()
            assert student_coins.snapshot(db, student_id)["balance"] == 5
    finally:
        with Session(engine) as db:
            db.execute(delete(StudentCoinEvent).where(StudentCoinEvent.student_id == student_id))
            db.execute(delete(User).where(User.id == student_id))
            db.execute(delete(User).where(User.id == parent_id))
            db.commit()


@pytest.mark.integration
def test_course_only_enrolment_scopes_student_topics_and_preserves_history(auth_client, monkeypatch):
    from app.models import AssessmentCurriculumSnapshot, CourseSubject
    from app.services import course_enrolment, community, tutor_sessions

    monkeypatch.setattr(course_enrolment, "enabled", lambda: True)
    client, username, password = auth_client
    db = next(app.dependency_overrides[get_db]())
    admin = db.scalar(select(User).where(User.username == username))
    suffix = uuid.uuid4().hex[:10]
    parent = User(username=f"course-parent-{suffix}", display_name="Course parent", role="parent",
                  password_hash=hash_password(password), must_change_password=False)
    operator = User(username=f"course-operator-{suffix}", display_name="Course operator", role="operator",
                    password_hash=hash_password(password), must_change_password=False)
    db.add_all([parent, operator])
    db.flush()
    topics = {}
    books = {}
    for course in course_enrolment.COURSES:
        if db.get(CourseSubject, (course, "maths")) is None:
            db.add(CourseSubject(course_id=course, subject_id="maths"))
        book = Textbook(course_id=course, subject_id="maths", title=f"Maths {course} {suffix}",
                        edition="1", publisher="Fixture", group_label="unit",
                        status="published", created_by=admin.id)
        db.add(book)
        db.flush()
        books[course] = book
        group = TextbookGroup(textbook_id=book.id, code="1", title="Unit 1", sequence=1, status="published")
        db.add(group)
        db.flush()
        topic = TextbookTopic(textbook_id=book.id, group_id=group.id, course_id=course, subject_id="maths",
                              code="1", title=f"Maths {course}", sequence=1, status="published")
        db.add(topic)
        db.flush()
        topics[course] = topic
        db.add(TextbookStructureVersion(textbook_id=book.id, version_number=1,
            published_by=admin.id, snapshot={"groups": [{"code": group.code, "title": group.title,
                "topics": [{"code": topic.code, "title": topic.title, "topicRef": topic.public_ref}]}]}))
        db.add(TextbookTopicContentVersion(topic_id=topic.id, version_number=1, status="published",
            source_manifest=[], extraction_manifest={}, published_by=admin.id))
    db.commit()

    login = client.post("/api/v1/auth/login", json={"username": username, "password": password}).json()
    headers = {"X-CSRF-Token": login["csrfToken"]}
    assert client.post("/api/v1/admin/course-subjects/iprimary/maths", headers=headers, json={}).status_code == 204
    account = {"name": "Course learner", "role": "student", "password": password, "parentId": str(parent.id)}
    learners = {}
    for course in course_enrolment.COURSES:
        response = client.post("/api/v1/admin/accounts", headers=headers, json={
            **account, "username": f"course-{course}-{suffix}", "courseId": course, "subjects": ["maths"],
        })
        assert response.status_code == 201, response.text
        learners[course] = uuid.UUID(response.json()["id"])

    rejected = client.post("/api/v1/admin/accounts", headers=headers, json={
        **account, "username": f"invalid-course-{suffix}", "courseId": "iprimary", "subjects": ["biology"],
    })
    assert rejected.status_code == 422
    for course, learner in learners.items():
        assert community.course_ids(db, learner) == {course}
        assert db.scalar(select(StudentProgression).where(StudentProgression.student_id == learner)) is None
        covered = client.get(f"/api/v1/admin/students/{learner}/coverage", params={"subjectId": "maths"}).json()
        assert covered["courseId"] == course
        references = {item["topicRef"] for item in covered["coveredTopics"]}
        assert topics[course].public_ref in references
        assert all(topic.public_ref not in references for key, topic in topics.items() if key != course)

    readiness = client.get("/api/v1/admin/course-readiness/ilower-secondary/maths")
    assert readiness.status_code == 200
    assert readiness.json()["topics"][0]["topicRef"] == topics["ilower-secondary"].public_ref
    assert readiness.json()["topics"][0]["flashcardsReleased"] is False
    learner = learners["igcse"]
    historical = snapshot(db, f"course-only-{suffix}", learner, "maths")
    assert historical.grade is None and historical.term is None and historical.plan_id is None
    assert str(topics["igcse"].id) in historical.covered_topic_ids
    transfer = client.post("/api/v1/admin/students", headers=headers, json={
        "id": str(learner), "name": account["name"], "parentId": str(parent.id),
        "courseId": "iprimary", "subjects": ["maths"],
    })
    assert transfer.status_code == 200, transfer.text
    assert transfer.json()["level"] == "iPrimary"
    assert db.get(AssessmentCurriculumSnapshot, historical.id).course_id == "igcse"

    student_client = TestClient(app, base_url="http://localhost")
    student = db.get(User, learner)
    student.must_change_password = False
    db.commit()
    student_login = student_client.post("/api/v1/auth/login", json={"username": student.username, "password": password})
    assert student_login.status_code == 200
    result = student_client.get("/api/v1/student/course-topics", params={"subjectId": "maths"}).json()
    assert result["courseId"] == "iprimary"
    assert student_client.get(
        f"/api/v1/student/textbooks/{books['iprimary'].public_ref}/topics/{topics['iprimary'].public_ref}"
    ).status_code == 200
    assert student_client.get(
        f"/api/v1/student/textbooks/{books['igcse'].public_ref}/topics/{topics['igcse'].public_ref}"
    ).status_code == 404
    options = tutor_sessions.options(db, learner)
    assert [t.topicRef for item in options.subjects for t in item.topics] == [topics["iprimary"].public_ref]
    assert student_client.get("/api/v1/student/course-topics", params={"subjectId": "biology"}).status_code == 409

    operator_client = TestClient(app, base_url="http://localhost")
    operator_login = operator_client.post("/api/v1/auth/login", json={
        "username": operator.username, "password": password,
    }).json()
    operator_headers = {"X-CSRF-Token": operator_login["csrfToken"]}
    assert operator_client.get("/api/v1/state").json()["catalog"]["courseOnlyEnrolment"] is True
    empty = operator_client.post("/api/v1/staff/accounts", headers=operator_headers, json={
        **account, "username": f"empty-course-{suffix}", "courseId": "iprimary", "subjects": [],
    })
    assert empty.status_code == 201, empty.text
    assert operator_client.post("/api/v1/admin/students", headers=operator_headers, json={
        "id": empty.json()["id"], "name": "Attempted transfer", "parentId": str(parent.id),
        "courseId": "ilower-secondary", "subjects": [],
    }).status_code == 403

    parent_client = TestClient(app, base_url="http://localhost")
    assert parent_client.post("/api/v1/auth/login", json={
        "username": parent.username, "password": password,
    }).status_code == 200
    rows = parent_client.get("/api/v1/state").json()["students"]
    assert {row["id"] for row in rows} == {*(str(value) for value in learners.values()), empty.json()["id"]}
    assert all(not row["grade"] and not row["term"] for row in rows)


@pytest.mark.integration
def test_student_navigation_preferences_only_change_the_regular_menu(auth_client):
    client, username, password = auth_client
    path = "/api/v1/admin/student-navigation"
    assert client.get(path).status_code == 401
    login = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    headers = {"X-CSRF-Token": login.json()["csrfToken"]}
    expected = dict.fromkeys(("progress", "plan", "subjects", "textbooks", "flashcards", "exams", "community"), True)
    assert client.get(path).json() == expected
    assert client.post(f"{path}/textbooks", json={"visible": False}).status_code == 403
    for link in ("today", "profile", "security", "practice", "tutors", "tutor-room"):
        assert client.post(f"{path}/{link}", headers=headers, json={"visible": False}).status_code == 404
    assert client.post(f"{path}/textbooks", headers=headers, json={"visible": False}).status_code == 200
    assert client.get(path).json() == {**expected, "textbooks": False}
    assert set(client.get("/api/v1/admin/student-feature-audiences").json()) == {"tutor_text", "tutor_voice", "tutor_tools"}

    db = next(app.dependency_overrides[get_db]())
    suffix = uuid.uuid4().hex
    parent = User(username=f"nav-parent-{suffix}", display_name="Parent", role="parent",
                  password_hash=hash_password(password), must_change_password=False)
    pupil = User(username=f"nav-student-{suffix}", display_name="Student", role="student",
                 password_hash=hash_password(password), must_change_password=False)
    db.add_all([parent, pupil])
    db.flush()
    db.add(StudentProfile(student_id=pupil.id, parent_id=parent.id))
    db.commit()

    with TestClient(app, base_url="http://localhost") as student:
        sign_in = student.post("/api/v1/auth/login", json={"username": pupil.username, "password": password})
        student_headers = {"X-CSRF-Token": sign_in.json()["csrfToken"]}
        assert student.get(path).status_code == 403
        assert student.post(f"{path}/textbooks", headers=student_headers, json={"visible": True}).status_code == 403
        assert student.get("/api/v1/student/ai-coins").json()["navigation"] == {**expected, "textbooks": False}
        assert student.get("/api/v1/student/textbooks").status_code == 200
        assert client.post(f"/api/v1/admin/learners/{pupil.public_ref}/premier", headers=headers,
                           json={"premier": True}).status_code == 200
        assert student.get("/api/v1/student/ai-coins").json()["navigation"] == expected
