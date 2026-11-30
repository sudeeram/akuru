import uuid
import math
import re
import unicodedata
from collections import Counter
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import DomainError
from app.models import (
    Document, DocumentAsset, DocumentBlock, DocumentPage, DocumentVersion, RetrievalChunk,
    Textbook, TextbookGroup, TextbookTopic, TextbookTopicContentVersion, TutorSession,
)
from app.schemas.tutor_sources import TutorCitation, TutorCitationContextResponse, TutorSourceSearchResponse
from app.security import Principal
from app.services import curriculum_plans, tutor_sessions
from app.services.assessment_access import TutorCapability, require_tutor_access
from app.services.embeddings import embed_texts
from app.storage.base import ObjectStorage, StoredObject


def _chunk_id(citation_ref: str) -> uuid.UUID:
    if not citation_ref.startswith("citation_"):
        raise DomainError("tutor_citation_not_found", "Citation not found.", 404)
    try:
        return uuid.UUID(hex=citation_ref.removeprefix("citation_"))
    except ValueError as error:
        raise DomainError("tutor_citation_not_found", "Citation not found.", 404) from error


def _session(db: Session, settings: Settings, principal: Principal, session_ref: str) -> TutorSession:
    row = tutor_sessions._owned_session(db, principal.user.id, session_ref, channel=("chat", "practice_tutor"))
    require_tutor_access(db, settings, principal.user.id, TutorCapability.TOOLS,
                         row.subject_id, "tutor_sources", topic_id=row.active_topic_id)
    if row.status != "active":
        raise DomainError("tutor_session_ended", "This tutor session has ended.", 409)
    coverage = curriculum_plans.student_coverage(db, principal.user.id, row.subject_id)
    active = db.get(TextbookTopic, row.active_topic_id)
    if coverage.status != "ready" or not active or active.public_ref not in {
        item.topicRef for item in coverage.coveredTopics
    }:
        raise DomainError("tutor_topic_not_eligible", "The active Tutor topic is no longer eligible.", 409)
    return row


def _published_version(db: Session, topic: TextbookTopic) -> TextbookTopicContentVersion | None:
    return db.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "published",
    ).order_by(TextbookTopicContentVersion.version_number.desc()))


def _asset(db: Session, chunk: RetrievalChunk, page: DocumentPage) -> DocumentAsset | None:
    asset_id = chunk.source_asset_id or page.render_asset_id
    asset = db.get(DocumentAsset, asset_id) if asset_id else None
    return asset if asset and asset.document_version_id == chunk.document_version_id else None


def _citation(db: Session, session: TutorSession, chunk: RetrievalChunk,
              confidence: float) -> TutorCitation:
    topic = db.get(TextbookTopic, chunk.topic_id)
    group = db.get(TextbookGroup, topic.group_id)
    book = db.get(Textbook, topic.textbook_id)
    document = db.get(Document, chunk.document_id)
    document_version = db.get(DocumentVersion, chunk.document_version_id)
    block = db.get(DocumentBlock, chunk.source_item_id)
    page = db.scalar(select(DocumentPage).where(
        DocumentPage.document_version_id == chunk.document_version_id,
        DocumentPage.page_number == chunk.page_number))
    if not document or document.review_state != "published" or document.removed_at or not document_version \
            or not block or block.needs_review or not page:
        raise DomainError("tutor_citation_not_found", "Citation not found.", 404)
    asset = _asset(db, chunk, page)
    if not asset:
        raise DomainError("tutor_citation_asset_missing", "The authorized citation image is unavailable.", 409)
    label = page.printed_page_label or page.page_metadata.get("printedPageLabel")
    citation_ref = f"citation_{chunk.id.hex}"
    base = f"/api/v1/tutoring/sessions/{session.public_ref}/sources/{citation_ref}"
    return TutorCitation(citationRef=citation_ref, documentVersion=document_version.version_number,
        textbookTitle=book.title, textbookEdition=book.edition, topicRef=topic.public_ref,
        topicCode=topic.code, topicTitle=topic.title, groupLabel=book.group_label,
        groupCode=group.code, groupTitle=group.title, contentKind=block.block_kind,
        passage=chunk.content, pdfPageIndex=page.page_number - 1, pdfPageNumber=page.page_number,
        printedPageLabel=str(label) if label else None,
        pageReference=f"printed page {label} (PDF page {page.page_number})" if label else f"PDF page {page.page_number}",
        boundingBox=chunk.bounding_box, confidence=round(max(0, min(1, confidence)), 6),
        assetRef=f"asset_{asset.id.hex}", sourceUrl=base, assetUrl=base + "/asset")


def _active_chunks(db: Session, session: TutorSession):
    topic = db.get(TextbookTopic, session.active_topic_id)
    version = _published_version(db, topic)
    if not version:
        return topic, None, None
    book = db.get(Textbook, topic.textbook_id)
    if topic.status != "published" or book.status != "published":
        return topic, None, None
    return topic, version, book


_SEARCH_STOP = frozenset('a an the this that these those is are was were be being been of in on at to from for with and or but it its by as me my i you your we our can could should would do does did have has had how why what which when where please explain describe show use using teach calculate about topic unit textbook source states matter so then than same also not only some very more less much many each any if just even always us them their there here such through rather out up down given take part answer ask short revision question questions tell write identify make necessarily exactly really completely definition define mean means vs'.split())


def _terms(text: str) -> set[str]:
    text = unicodedata.normalize('NFKC', text).lower()
    aliases = {'evaporate':'evaporation','evaporates':'evaporation','evaporating':'evaporation','evaporated':'evaporation','boils':'boiling','boil':'boiling','melts':'melting','melt':'melting','freezes':'freezing','freeze':'freezing'}
    aliases.update({
        'respire': 'respiration', 'respires': 'respiration', 'respiring': 'respiration',
        'photosynthesise': 'photosynthesis', 'photosynthesises': 'photosynthesis',
        'photosynthesising': 'photosynthesis', 'photosynthesize': 'photosynthesis',
        'photosynthesizes': 'photosynthesis', 'photosynthesizing': 'photosynthesis',
        'plants': 'plant', 'cells': 'cell', 'enzymes': 'enzyme', 'chromosomes': 'chromosome',
        'nuclei': 'nucleus', 'gametes': 'gamete', 'membranes': 'membrane',
        'vaccinate': 'vaccination', 'vaccinated': 'vaccination', 'vaccinations': 'vaccination',
    })
    return {aliases.get(word, word) for word in re.findall(r'[^\W_]+', text) if len(word) > 1 and word not in _SEARCH_STOP}


def _rank_evidence(query: str, records: list[tuple], approved_assets: set[str], threshold: float):
    """Combine lexical evidence with vectors; exact approved figure IDs win.

    Lexical fallback uses discriminative overlap or a single exact concept in
    factual content, without lowering the global vector threshold. Exercise prompts alone are not answer evidence.
    This score ranks evidence; it is not a measured probability of correctness.
    """
    wanted = _terms(query)
    requested_figures = set(re.findall(r'\bfig(?:ure)?\.?\s*(\d+(?:\.\d+)+)\b', query, re.I))
    explicit_exercise = bool(re.search(r'\b(?:chapter\s+)?question\s+\d+', query, re.I))
    evidence_texts = [chunk.content if explicit_exercise else re.split(r"\bCHAPTER QUESTIONS\b", chunk.content, flags=re.I)[0] for chunk, _, _ in records]
    documents = [_terms(text) for text in evidence_texts]
    frequency = Counter(term for terms in documents for term in terms)
    # Unknown phrasing must not dilute known evidence terms out of a long
    # student's question. Single exact concepts have a separate factual-content check.
    weights = {term: math.log(1 + len(records) / (1 + frequency[term]))
               for term in wanted if frequency[term]}
    total = sum(weights.values()) or 1
    ranked = []
    explicit_exercise = bool(re.search(r'\b(?:chapter\s+)?question\s+\d+', query, re.I))
    for (chunk, block, distance), terms, evidence_text in zip(records, documents, evidence_texts):
        if not evidence_text.strip():
            continue
        if not block or block.block_kind in {'heading', 'answer_space'}:
            continue
        if block.block_kind in {'question', 'subpart'} and not explicit_exercise:
            continue
        overlap = wanted & terms
        coverage = sum(weights[term] for term in overlap) / total
        lexical = min(.90, .45 + .45 * coverage) if len(overlap) >= 2 and coverage >= .25 else 0
        concept_match = overlap & {"evaporation", "boiling", "melting", "freezing", "condensation", "sublimation", "diffusion", "solubility", "respiration", "photosynthesis", "osmosis", "vaccination", "mitosis", "meiosis"}
        if (len(wanted) == 1 or concept_match) and overlap and block.block_kind not in {"image", "diagram", "question", "subpart"}:
            lexical = max(lexical, .85)
        vector = max(0, 1 - float(distance))
        if evidence_text != chunk.content and not overlap:
            vector = 0
        score = max(vector, lexical)
        figures = set(re.findall(r'\bfig(?:ure)?\.?\s*(\d+(?:\.\d+)+)\b', chunk.content, re.I))
        exact_visual = bool(requested_figures & figures and block.block_kind in {'diagram', 'image'}
                            and str(block.source_asset_id) in approved_assets)
        if requested_figures and block.block_kind in {'diagram', 'image'} and not exact_visual:
            continue
        if exact_visual:
            score = 1.0
        if score >= threshold:
            ranked.append((chunk, score, exact_visual))
    ordered = sorted(ranked, key=lambda item: (-int(item[2]), -item[1], item[0].page_number, item[0].source_ordinal))
    seen, unique = set(), []
    for item in ordered:
        key = (getattr(item[0], "topic_id", None), item[0].page_number, " ".join(item[0].content.split()))
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def authorized_topics(db, settings, principal, session):
    """Shared authorization for subject search, citation opening and nearby context."""
    if getattr(session, "chat_scope", "topic") == "topic":
        topic, version, book = _active_chunks(db, session)
        return [(topic, version, book)] if version else []
    choice = next((s for s in tutor_sessions.options(db, principal.user.id, settings).subjects
                   if s.id == session.subject_id), None)
    result = []
    for item in choice.topics if choice else []:
        topic = db.scalar(select(TextbookTopic).where(TextbookTopic.public_ref == item.topicRef,
            TextbookTopic.subject_id == session.subject_id, TextbookTopic.status == "published"))
        if not topic:
            continue
        try:
            require_tutor_access(db, settings, principal.user.id, TutorCapability.TEXT,
                session.subject_id, "tutor_text", topic_id=topic.id)
            require_tutor_access(db, settings, principal.user.id, TutorCapability.TOOLS,
                session.subject_id, "tutor_sources", topic_id=topic.id)
        except DomainError as error:
            if error.status_code not in {403, 409}:
                raise
            continue
        _, version, book = _active_chunks(db, SimpleNamespace(active_topic_id=topic.id))
        if version:
            result.append((topic, version, book))
    return result


def search(db: Session, settings: Settings, principal: Principal, session_ref: str,
           query: str, edition: str | None, limit: int) -> TutorSourceSearchResponse:
    session = _session(db, settings, principal, session_ref)
    scopes = [(t, v, b) for t, v, b in authorized_topics(db, settings, principal, session)
              if not edition or b.edition == edition]
    if not scopes:
        return TutorSourceSearchResponse(status="evidence_insufficient",
            message="No approved textbook topic is available.", query=query)
    vector = embed_texts(settings, [query])[0]
    distance = RetrievalChunk.embedding.cosine_distance(vector)
    # Exact topic/version pairs prevent withdrawn or obsolete evidence entering a subject result.
    from sqlalchemy import or_, and_
    pairs = or_(*(and_(RetrievalChunk.topic_id == t.id,
        RetrievalChunk.topic_content_version_id == v.id) for t, v, _ in scopes))
    rows = db.execute(select(RetrievalChunk, DocumentBlock, distance.label("distance")).join(
        DocumentBlock, DocumentBlock.id == RetrievalChunk.source_item_id).where(
        RetrievalChunk.status == "active", RetrievalChunk.source_type == "textbook_section",
        pairs, DocumentBlock.needs_review.is_(False),
    ).order_by(distance, RetrievalChunk.page_number, RetrievalChunk.source_ordinal)).all()
    approved_assets = {item['documentAssetId'] for _, version, _ in scopes
                       for item in version.extraction_manifest.get('visualAssets', [])}
    ranked = _rank_evidence(query, rows, approved_assets, settings.tutor_retrieval_min_score)
    citations = []
    for chunk, confidence, _ in ranked:
        try:
            citations.append(_citation(db, session, chunk, confidence))
        except DomainError:
            continue
        if len(citations) >= limit:
            break
    scope_label = "subject" if getattr(session, "chat_scope", "topic") == "subject" else "topic"
    return TutorSourceSearchResponse(status="exact" if citations else "evidence_insufficient",
        message=f"Exact approved {scope_label} evidence found." if citations else
            f"AKURU could not find an exact approved passage in this {scope_label}. Do not invent a citation.",
        query=query, citations=citations)


def get_citation(db: Session, settings: Settings, principal: Principal, session_ref: str,
                 citation_ref: str) -> TutorCitation:
    session = _session(db, settings, principal, session_ref)
    versions = {(topic.id, version.id) for topic, version, _ in authorized_topics(db, settings, principal, session)}
    chunk = db.get(RetrievalChunk, _chunk_id(citation_ref))
    if not chunk or chunk.status != "active" or chunk.source_type != "textbook_section" or (chunk.topic_id, chunk.topic_content_version_id) not in versions:
        raise DomainError("tutor_citation_not_found", "Citation not found.", 404)
    return _citation(db, session, chunk, 1)


def nearby_context(db: Session, settings: Settings, principal: Principal, session_ref: str,
                   citation_ref: str, radius: int) -> TutorCitationContextResponse:
    selected = get_citation(db, settings, principal, session_ref, citation_ref)
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref, channel=("chat", "practice_tutor"))
    selected_chunk = db.get(RetrievalChunk, _chunk_id(citation_ref))
    chunks = db.scalars(select(RetrievalChunk).where(
        RetrievalChunk.status == "active", RetrievalChunk.source_type == "textbook_section",
        RetrievalChunk.topic_content_version_id == selected_chunk.topic_content_version_id,
        RetrievalChunk.document_version_id == selected_chunk.document_version_id,
        RetrievalChunk.topic_id == selected_chunk.topic_id,
        RetrievalChunk.source_ordinal.between(max(0, selected_chunk.source_ordinal - radius),
                                               selected_chunk.source_ordinal + radius),
    ).order_by(RetrievalChunk.source_ordinal)).all()
    nearby = [get_citation(db, settings, principal, session_ref, f"citation_{chunk.id.hex}")
              for chunk in chunks if chunk.id != selected_chunk.id]
    return TutorCitationContextResponse(citation=selected, nearbyPassages=nearby,
        groundingInstruction="Explain only from these approved passages. Preserve each exact page reference and do not invent quotations.")


def open_asset(db: Session, settings: Settings, principal: Principal, storage: ObjectStorage,
               session_ref: str, citation_ref: str) -> StoredObject:
    citation = get_citation(db, settings, principal, session_ref, citation_ref)
    asset = db.get(DocumentAsset, uuid.UUID(hex=citation.assetRef.removeprefix("asset_")))
    try:
        return storage.get(asset.object_key, asset.mime_type)
    except FileNotFoundError as error:
        raise DomainError("tutor_citation_asset_missing", "The authorized citation image is unavailable.", 404) from error
