from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import uuid
from pathlib import PurePath
from datetime import datetime, timezone

from sqlalchemy import Text, cast, func, select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.services import course_enrolment
from app.models import (
    AssessmentCurriculumSnapshot, AuditEvent, Course, CurriculumPlan, CurriculumPlanTopic, Document, DocumentBlock,
    DocumentJob, DocumentPage, DocumentVersion, FlashcardDeck, ImprovementRecommendation, OfficialQuestionTopicMapping,
    RetrievalChunk, StudyPlanItem, Subject, Textbook, TextbookGroup, TextbookStructureVersion,
    TextbookTopic, TextbookTopicContentSource, TextbookTopicContentVersion, TextbookTopicDocument,
    TextbookTopicVisualAsset, DocumentAsset,
    TopicRetrievalPreflight,
    TopicMastery, User, WeaknessDiagnosis,
)
from app.schemas.textbook_structures import (
    GroupResponse, GroupSaveRequest, PublishStructureRequest, PublishTopicContentRequest, ReorderRequest,
    TextbookCreateRequest, TextbookListResponse, TextbookResponse, TextbookUpdateRequest,
    TopicDocumentSourceResponse, TopicLaunchReadinessResponse, TopicRetrievalPreflightResponse,
    TopicReviewChecklistResponse, TopicVisualAssetResponse,
    TopicReadinessResponse, TopicResponse, TopicSaveRequest,
)
from app.security import Principal
from app.queue import DocumentQueue
from app.storage.base import ObjectStorage
from app.schemas.documents import DocumentType, DocumentUploadResponse, TopicPartBatchRequest, TopicPartSuggestion
from app.services import documents
from app.config import get_settings
from app.services.embeddings import embed_texts
from app.services import topic_quality
from app.services import curriculum_plans


def _book(db: Session, textbook_ref: str, *, include_archived: bool = False) -> Textbook:
    row = db.scalar(select(Textbook).where(Textbook.public_ref == textbook_ref))
    if not row or (row.status == "archived" and not include_archived):
        raise DomainError("textbook_not_found", "The textbook could not be found.", 404)
    return row


def _group(db: Session, book: Textbook, group_ref: str) -> TextbookGroup:
    row = db.scalar(select(TextbookGroup).where(
        TextbookGroup.public_ref == group_ref, TextbookGroup.textbook_id == book.id,
    ))
    if not row:
        raise DomainError("textbook_group_not_found", "The textbook group could not be found.", 404)
    return row


def _topic(db: Session, book: Textbook, topic_ref: str) -> TextbookTopic:
    row = db.scalar(select(TextbookTopic).where(
        TextbookTopic.public_ref == topic_ref, TextbookTopic.textbook_id == book.id,
    ))
    if not row:
        raise DomainError("textbook_topic_not_found", "The textbook topic could not be found.", 404)
    return row


def _topic_references(db: Session, topic_id: uuid.UUID) -> dict[str, int]:
    models = {
        "documents": (TextbookTopicDocument, TextbookTopicDocument.topic_id),
        "coverage": (CurriculumPlanTopic, CurriculumPlanTopic.topic_id),
        "questions": (OfficialQuestionTopicMapping, OfficialQuestionTopicMapping.topic_id),
        "retrieval": (RetrievalChunk, RetrievalChunk.topic_id),
        "mastery": (TopicMastery, TopicMastery.topic_id),
        "weaknesses": (WeaknessDiagnosis, WeaknessDiagnosis.topic_id),
        "recommendations": (ImprovementRecommendation, ImprovementRecommendation.topic_id),
        "studyPlans": (StudyPlanItem, StudyPlanItem.topic_id),
    }
    references = {
        name: int(db.scalar(select(func.count()).select_from(model).where(column == topic_id)) or 0)
        for name, (model, column) in models.items()
    }
    # Assessment snapshots deliberately retain topic UUIDs internally as immutable historical evidence.
    references["assessmentSnapshots"] = int(db.scalar(
        select(func.count()).select_from(AssessmentCurriculumSnapshot).where(
            cast(AssessmentCurriculumSnapshot.covered_topic_ids, Text).contains(str(topic_id)),
        )
    ) or 0)
    return references


def _structure_version(db: Session, textbook_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.max(TextbookStructureVersion.version_number)).where(
        TextbookStructureVersion.textbook_id == textbook_id,
    )) or 0)


def _topic_readiness(db: Session, topic: TextbookTopic) -> TopicReadinessResponse:
    links = db.scalars(select(TextbookTopicDocument).where(TextbookTopicDocument.topic_id == topic.id)).all()
    text_links = [link for link in links if link.role != "visual_reference" and link.review_status != "superseded"]
    version = int(db.scalar(select(func.max(TextbookTopicContentVersion.version_number)).where(
        TextbookTopicContentVersion.topic_id == topic.id,
    )) or 0)
    superseded_versions = int(db.scalar(select(func.count()).select_from(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "superseded",
    )) or 0)
    statuses = [link.review_status for link in text_links]
    version_ids = [link.document_version_id for link in text_links]
    unresolved_pages = int(db.scalar(select(func.count()).select_from(DocumentPage).where(
        DocumentPage.document_version_id.in_(version_ids), DocumentPage.needs_review.is_(True),
    )) or 0) if version_ids else 0
    unresolved_blocks = int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
        DocumentBlock.document_version_id.in_(version_ids), DocumentBlock.needs_review.is_(True),
    )) or 0) if version_ids else 0
    average = float(db.scalar(select(func.avg(DocumentBlock.confidence)).where(
        DocumentBlock.document_version_id.in_(version_ids),
    )) or 0) if version_ids else 0
    primary = sum(link.role == "primary" for link in text_links)
    processing = sum(value in {"pending", "processing"} for value in statuses)
    review = sum(value == "needs_review" for value in statuses)
    failed = sum(value == "failed" for value in statuses)
    source_ready = bool(primary) and all(value in {"ready", "published"} for value in statuses)
    published = db.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id, TextbookTopicContentVersion.status == "published",
    ))
    live_fingerprints = []
    for link in text_links:
        job = db.scalar(select(DocumentJob).where(
            DocumentJob.document_version_id == link.document_version_id,
            DocumentJob.status.in_(("completed", "needs_review")),
        ).order_by(DocumentJob.completed_at.desc().nullslast()))
        blocks = db.scalars(select(DocumentBlock).where(
            DocumentBlock.document_version_id == link.document_version_id,
        ).order_by(DocumentBlock.page_id, DocumentBlock.sequence_number)).all()
        digest = hashlib.sha256("\n".join(
            f"{block.id}:{block.sequence_number}:{block.block_kind}:{block.text}:{block.latex or ''}:{json.dumps(block.block_metadata.get('scientificContent'), sort_keys=True)}"
            for block in blocks).encode()).hexdigest()
        live_fingerprints.append({"documentVersionId": str(link.document_version_id), "role": link.role,
                                  "sequence": link.sequence,
                                  "extractionVersion": job.extraction_version if job else "",
                                  "reviewedContentHash": digest})
    visual_links = {link.document_version_id: link for link in links if link.role == "visual_reference"}
    visual_statuses = [link.review_status for link in visual_links.values()]
    visual_processing = sum(value in {"pending", "processing"} for value in visual_statuses)
    visual_failed = sum(value == "failed" for value in visual_statuses)
    visual_pages = db.scalars(select(DocumentPage).where(
        DocumentPage.document_version_id.in_(list(visual_links)))).all() if visual_links else []
    visual_missing_labels = sum(not page.printed_page_label or
        page.page_metadata.get("printedPageLabelConfirmed") is not True for page in visual_pages)
    for version_id, link in visual_links.items():
        assets = db.scalars(select(TextbookTopicVisualAsset).where(
            TextbookTopicVisualAsset.topic_id == topic.id,
            TextbookTopicVisualAsset.document_version_id == version_id,
            TextbookTopicVisualAsset.status == "approved",
        ).order_by(TextbookTopicVisualAsset.public_ref)).all()
        job = db.scalar(select(DocumentJob).where(
            DocumentJob.document_version_id == version_id,
            DocumentJob.status.in_(("completed", "needs_review")),
        ).order_by(DocumentJob.completed_at.desc().nullslast()))
        pages = db.scalars(select(DocumentPage).where(
            DocumentPage.document_version_id == version_id).order_by(DocumentPage.page_number)).all()
        live_fingerprints.append({"documentVersionId": str(version_id), "role": "visual_reference",
            "sequence": link.sequence, "extractionVersion": job.extraction_version if job else "",
            "reviewedContentHash": hashlib.sha256("|".join(
                [*(f"page:{page.page_number}:{page.printed_page_label or ''}" for page in pages),
                 *(f"{asset.public_ref}:{asset.status}:{asset.caption}:{asset.alt_text}" for asset in assets)]
            ).encode()).hexdigest()})
    published_fingerprints = [{key: row.get(key) for key in (
        "documentVersionId", "role", "sequence", "extractionVersion", "reviewedContentHash"
    )} for row in (published.source_manifest if published else [])]
    has_draft_changes = not published or live_fingerprints != published_fingerprints
    reconstruction_links = [link for link in text_links if any(
        page.page_metadata.get("paragraphReconstructionVersion")
        for page in db.scalars(select(DocumentPage).where(
            DocumentPage.document_version_id == link.document_version_id)).all()
    )]
    final_reviews_ready = (not has_draft_changes) or all(
        documents.final_document(db, link.document_id).confirmed for link in reconstruction_links
    )
    # Prepared packages need an explicit whole-document decision, even when all
    # ordinary blocks have individually been marked reviewed.
    prepared_links = [link for link in text_links if
                      db.get(Document, link.document_id).source_metadata.get("preparedPackage")]
    final_reviews_ready = final_reviews_ready and all(
        documents.final_document(db, link.document_id).confirmed
        and bool(db.get(Document, link.document_id).source_metadata.get("preparedReview"))
        for link in prepared_links
    )
    quality = topic_quality.report(db, topic)
    pending_visuals = int(db.scalar(select(func.count()).select_from(TextbookTopicVisualAsset).where(
        TextbookTopicVisualAsset.topic_id == topic.id, TextbookTopicVisualAsset.status == "selected",
    )) or 0)
    ready = source_ready and not unresolved_pages and not unresolved_blocks and quality["passed"] and has_draft_changes and final_reviews_ready and not pending_visuals and not visual_processing and not visual_failed and not visual_missing_labels
    if published: state = "published"
    elif not links: state = "no_document"
    elif failed: state = "failed"
    elif processing: state = "processing"
    elif review or unresolved_pages or unresolved_blocks: state = "needs_review"
    elif ready: state = "ready"
    else: state = "needs_review"
    checks = [
        {"code": "primary_source", "passed": primary > 0, "message": "At least one primary textbook part is required."},
        {"code": "processing_complete", "passed": processing == 0, "message": "All processing jobs must finish."},
        {"code": "extraction_review", "passed": review == 0 and unresolved_pages == 0 and unresolved_blocks == 0,
         "message": "Every flagged page and block must be reviewed."},
        {"code": "no_failures", "passed": failed == 0, "message": "Failed textbook parts must be retried or removed."},
        {"code": "quality_gate", "passed": quality["passed"],
         "message": "Every topic PDF must meet page, OCR, formula, diagram, printed-page and retrieval thresholds."},
        {"code": "final_document_review", "passed": final_reviews_ready,
         "message": "Confirm the complete reviewed document that AKURU will publish."},
        {"code": "visual_review", "passed": pending_visuals == 0,
         "message": "Every selected diagram, image or table needs approval and accessible text."},
        {"code": "visual_page_labels", "passed": visual_missing_labels == 0,
         "message": "Every Visual Reference page needs an explicitly confirmed Printed page label."},
        {"code": "visual_processing", "passed": visual_processing == 0 and visual_failed == 0,
         "message": "Every Visual Reference must finish processing successfully."},
        {"code": "new_version", "passed": has_draft_changes,
         "message": "A published topic needs reviewed changes before another version is created."},
    ]
    return TopicReadinessResponse(state=state, ready=ready, contentVersion=version,
        supersededVersionCount=superseded_versions,
        hasDraftChanges=has_draft_changes,
        documentCount=len(links), primaryDocumentCount=primary, processingCount=processing,
        needsReviewCount=review, failedCount=failed, unresolvedPageCount=unresolved_pages,
        unresolvedBlockCount=unresolved_blocks, averageConfidence=round(average, 4), checks=checks)


def list_topic_sources(db: Session, textbook_ref: str, topic_ref: str) -> list[TopicDocumentSourceResponse]:
    book = _book(db, textbook_ref)
    topic = _topic(db, book, topic_ref)
    links = db.scalars(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
    ).order_by(TextbookTopicDocument.sequence)).all()
    published_source_ids = set(db.scalars(select(TextbookTopicContentSource.document_version_id).join(
        TextbookTopicContentVersion,
        TextbookTopicContentVersion.id == TextbookTopicContentSource.content_version_id,
    ).where(TextbookTopicContentVersion.topic_id == topic.id)).all())
    result = []
    source_tokens: dict[uuid.UUID, set[str]] = {}
    source_names: dict[uuid.UUID, str] = {}
    for link in links:
        version = db.get(DocumentVersion, link.document_version_id)
        blocks = db.scalars(select(DocumentBlock).where(
            DocumentBlock.document_version_id == link.document_version_id,
            DocumentBlock.needs_review.is_(False),
        )).all()
        source_tokens[link.document_version_id] = set(re.findall(
            r"[a-z0-9]+", " ".join(block.text.lower() for block in blocks if block.text),
        ))
        source_names[link.document_version_id] = version.original_filename if version else "Unavailable source"
    for link in links:
        document = db.get(Document, link.document_id)
        version = db.get(DocumentVersion, link.document_version_id)
        unresolved_pages = int(db.scalar(select(func.count()).select_from(DocumentPage).where(
            DocumentPage.document_version_id == link.document_version_id,
            DocumentPage.needs_review.is_(True),
        )) or 0)
        unresolved_blocks = int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
            DocumentBlock.document_version_id == link.document_version_id,
            DocumentBlock.needs_review.is_(True),
        )) or 0)
        source_pages = db.scalars(select(DocumentPage).where(
            DocumentPage.document_version_id == link.document_version_id)).all()
        page_count = len(source_pages)
        confirmed_page_labels = sum(bool(page.printed_page_label) and
            page.page_metadata.get("printedPageLabelConfirmed") is True for page in source_pages)
        missing_page_labels = page_count - confirmed_page_labels
        if link.role == "visual_reference":
            unresolved_pages, unresolved_blocks = missing_page_labels, 0
        if not document or not version:
            continue
        publishable_blocks = int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
            DocumentBlock.document_version_id == link.document_version_id,
            DocumentBlock.needs_review.is_(False),
            (func.length(func.trim(DocumentBlock.text)) > 0) | DocumentBlock.latex.is_not(None),
        )) or 0)
        visual_assets = int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
            DocumentBlock.document_version_id == link.document_version_id,
            DocumentBlock.block_kind.in_(("image", "diagram", "table")),
            DocumentBlock.source_asset_id.is_not(None),
        )) or 0)
        visual_statuses = list(db.scalars(select(TextbookTopicVisualAsset.status).where(
            TextbookTopicVisualAsset.topic_id == topic.id,
            TextbookTopicVisualAsset.document_version_id == link.document_version_id,
        )).all())
        own_tokens = source_tokens.get(link.document_version_id, set())
        duplicate_of = []
        if link.role == "primary" and link.review_status != "superseded" and own_tokens:
            for other in links:
                if other.document_version_id == link.document_version_id or other.role != "primary" or other.review_status == "superseded":
                    continue
                other_tokens = source_tokens.get(other.document_version_id, set())
                union = own_tokens | other_tokens
                if union and len(own_tokens & other_tokens) / len(union) >= 0.8:
                    duplicate_of.append(source_names[other.document_version_id])
        result.append(TopicDocumentSourceResponse(
            documentId=str(document.id), documentVersionId=str(version.id),
            filename=version.original_filename, role=link.role, sequence=link.sequence,
            reviewStatus=link.review_status, documentStatus=version.status,
            libraryReviewState=document.review_state,
            unresolvedPageCount=unresolved_pages, unresolvedBlockCount=unresolved_blocks,
            includedInRetrieval=link.role != "visual_reference",
            usedByPublishedVersion=link.document_version_id in published_source_ids,
            publishableBlockCount=publishable_blocks, visualAssetCount=visual_assets,
            selectedVisualCount=len(visual_statuses),
            approvedVisualCount=sum(value == "approved" for value in visual_statuses),
            pendingVisualCount=sum(value == "selected" for value in visual_statuses),
            pageCount=page_count, confirmedPageLabelCount=confirmed_page_labels,
            missingPageLabelCount=missing_page_labels,
            duplicateOf=duplicate_of,
        ))
    return result


def update_topic_source_role(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                             document_id: str, role: str) -> list[TopicDocumentSourceResponse]:
    book = _book(db, textbook_ref)
    topic = _topic(db, book, topic_ref)
    try:
        parsed_document_id = uuid.UUID(document_id)
    except ValueError as exc:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404) from exc
    link = db.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
        TextbookTopicDocument.document_id == parsed_document_id,
    ).with_for_update())
    if not link:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404)
    if link.review_status == "superseded":
        raise DomainError("historical_topic_source_immutable",
                          "This source belongs to an earlier Topic version and cannot be changed.", 409)
    if link.role == role:
        return list_topic_sources(db, textbook_ref, topic_ref)
    old_role = link.role
    link.role = role
    documents._refresh_topic_document_readiness(db, link.document_version_id, principal.user.id)
    _audit(db, principal, "textbook_topic_document.role_changed", "textbook_topic", topic.public_ref,
           {"textbookRef": book.public_ref, "documentId": str(link.document_id),
            "oldRole": old_role, "newRole": role,
            "retrievalEffect": "excluded" if role == "visual_reference" else "included_on_next_publication"})
    db.commit()
    return list_topic_sources(db, textbook_ref, topic_ref)


def apply_recommended_topic_source_roles(db: Session, principal: Principal, textbook_ref: str,
                                         topic_ref: str) -> list[TopicDocumentSourceResponse]:
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    links = db.scalars(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id).with_for_update()).all()
    if len(links) != 2:
        raise DomainError(
            "source_comparison_required",
            "Automatic configuration requires exactly the clean text PDF and its original scan. Choose roles manually for other source sets.",
            409,
        )
    versions = {link.document_version_id: db.get(DocumentVersion, link.document_version_id) for link in links}
    preferred = [link for link in links if re.search(r"(?:v\d+(?:\.\d+)?|clean|text)", versions[link.document_version_id].original_filename, re.I)]
    if len(preferred) != 1:
        raise DomainError("canonical_source_ambiguous",
                          "AKURU could not identify exactly one clean text source. Choose the roles manually.", 409)
    canonical = preferred[0]
    changes = []
    for link in links:
        next_role = "primary" if link is canonical else "visual_reference"
        if link.role != next_role:
            changes.append({"documentId": str(link.document_id), "oldRole": link.role, "newRole": next_role})
            link.role = next_role
    _audit(db, principal, "textbook_topic_document.recommended_roles_applied", "textbook_topic",
           topic.public_ref, {"textbookRef": book.public_ref, "changes": changes,
                              "canonicalFilename": versions[canonical.document_version_id].original_filename})
    db.commit()
    return list_topic_sources(db, textbook_ref, topic_ref)


def topic_review_checklist(db: Session, textbook_ref: str, topic_ref: str) -> TopicReviewChecklistResponse:
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    links = db.scalars(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
        TextbookTopicDocument.review_status != "superseded")).all()
    version_ids = [link.document_version_id for link in links if link.role != "visual_reference"]
    visual_version_ids = [link.document_version_id for link in links if link.role == "visual_reference"]
    remaining_pages = int(db.scalar(select(func.count()).select_from(DocumentPage).where(
        DocumentPage.document_version_id.in_(version_ids), DocumentPage.needs_review.is_(True))) or 0) if version_ids else 0
    remaining_blocks = int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
        DocumentBlock.document_version_id.in_(version_ids), DocumentBlock.needs_review.is_(True))) or 0) if version_ids else 0
    def count_kinds(kinds):
        return int(db.scalar(select(func.count()).select_from(DocumentBlock).where(
            DocumentBlock.document_version_id.in_(version_ids), DocumentBlock.block_kind.in_(kinds))) or 0) if version_ids else 0
    notation = count_kinds(("equation",)); tables = count_kinds(("table",))
    visuals = count_kinds(("image", "diagram"))
    pending_visuals = int(db.scalar(select(func.count()).select_from(TextbookTopicVisualAsset).where(
        TextbookTopicVisualAsset.topic_id == topic.id, TextbookTopicVisualAsset.status == "selected")) or 0)
    visual_page_count = int(db.scalar(select(func.count()).select_from(DocumentPage).where(
        DocumentPage.document_version_id.in_(visual_version_ids))) or 0) if visual_version_ids else 0
    confirmed_visual_pages = int(db.scalar(select(func.count()).select_from(DocumentPage).where(
        DocumentPage.document_version_id.in_(visual_version_ids),
        DocumentPage.printed_page_label.is_not(None), DocumentPage.printed_page_label != "")) or 0) if visual_version_ids else 0
    missing_visual_labels = visual_page_count - confirmed_visual_pages
    checks = [
        {"code": "reading_order", "label": "Page and block review", "passed": remaining_pages == 0 and remaining_blocks == 0,
         "message": f"{remaining_pages} pages and {remaining_blocks} blocks remain.", "href": "/#library"},
        {"code": "notation", "label": "Chemistry notation", "passed": remaining_blocks == 0,
         "message": f"{notation} equation or formula blocks are included in reviewed content.", "href": "/#library"},
        {"code": "tables", "label": "Tables", "passed": remaining_blocks == 0,
         "message": f"{tables} table blocks are included in reviewed content.", "href": "/#library"},
        {"code": "visual_assets", "label": "Selected visuals", "passed": pending_visuals == 0,
         "message": f"{visuals} image or diagram blocks found; {pending_visuals} selected assets need approval.",
         "href": "/#units"},
        {"code": "visual_page_labels", "label": "Visual Reference page labels",
         "passed": missing_visual_labels == 0,
         "message": f"{confirmed_visual_pages} of {visual_page_count} Visual Reference pages have confirmed Printed page labels.",
         "href": "/admin/textbooks/review"},
    ]
    return TopicReviewChecklistResponse(topicRef=topic.public_ref, topicTitle=topic.title,
        remainingPages=remaining_pages, remainingBlocks=remaining_blocks, notationBlocks=notation,
        tableBlocks=tables, visualBlocks=visuals, pendingVisualAssets=pending_visuals,
        visualPageCount=visual_page_count, confirmedVisualPageCount=confirmed_visual_pages,
        missingVisualPageLabelCount=missing_visual_labels, checks=checks)


def list_topic_visual_assets(db: Session, textbook_ref: str, topic_ref: str,
                             document_id: str) -> list[TopicVisualAssetResponse]:
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    try: parsed = uuid.UUID(document_id)
    except ValueError as exc: raise DomainError("topic_source_not_found", "Topic source not found.", 404) from exc
    link = db.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id, TextbookTopicDocument.document_id == parsed))
    if not link: raise DomainError("topic_source_not_found", "Topic source not found.", 404)
    version = db.get(DocumentVersion, link.document_version_id)
    blocks = db.scalars(select(DocumentBlock).where(
        DocumentBlock.document_version_id == link.document_version_id,
        DocumentBlock.block_kind.in_(("image", "diagram", "table")),
        DocumentBlock.source_asset_id.is_not(None),
    ).order_by(DocumentBlock.page_id, DocumentBlock.sequence_number)).all()
    selections = {row.document_asset_id: row for row in db.scalars(select(TextbookTopicVisualAsset).where(
        TextbookTopicVisualAsset.topic_id == topic.id,
        TextbookTopicVisualAsset.document_version_id == link.document_version_id)).all()}
    result = []
    seen_assets = set()
    for block in blocks:
        page = db.get(DocumentPage, block.page_id); asset = db.get(DocumentAsset, block.source_asset_id)
        if not page or not asset or asset.id in seen_assets: continue
        seen_assets.add(asset.id)
        selected = selections.get(asset.id)
        reviewed_caption = str(block.block_metadata.get("reviewedCaption", "")).strip()
        extracted_caption = reviewed_caption or block.text or ""
        result.append(TopicVisualAssetResponse(
            assetRef=selected.public_ref if selected else f"candidate_{asset.id.hex}",
            documentId=str(link.document_id), documentVersionId=str(link.document_version_id),
            documentAssetId=str(asset.id), filename=version.original_filename, sourceRole=link.role,
            kind=block.block_kind, page=page.page_number, printedPage=page.printed_page_label,
            boundingBox=block.bounding_box, extractedCaption=extracted_caption,
            status=selected.status if selected else "unselected",
            caption=selected.caption if selected else extracted_caption,
            altText=selected.alt_text if selected else "",
            contentUrl=f"/api/v1/documents/{link.document_id}/assets/{asset.id}/content"))
    return result


def update_topic_visual_asset(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                              document_id: str, asset_ref: str, status: str, caption: str,
                              alt_text: str) -> list[TopicVisualAssetResponse]:
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    candidates = list_topic_visual_assets(db, textbook_ref, topic_ref, document_id)
    candidate = next((row for row in candidates if row.assetRef == asset_ref or
                      f"candidate_{row.documentAssetId.replace('-', '')}" == asset_ref), None)
    if not candidate: raise DomainError("topic_visual_asset_not_found", "Visual asset not found.", 404)
    asset_id = uuid.UUID(candidate.documentAssetId)
    block = db.scalar(select(DocumentBlock).where(
        DocumentBlock.document_version_id == uuid.UUID(candidate.documentVersionId),
        DocumentBlock.source_asset_id == asset_id))
    row = db.scalar(select(TextbookTopicVisualAsset).where(
        TextbookTopicVisualAsset.topic_id == topic.id,
        TextbookTopicVisualAsset.document_asset_id == asset_id))
    if not row:
        row = TextbookTopicVisualAsset(topic_id=topic.id,
            document_version_id=uuid.UUID(candidate.documentVersionId), document_asset_id=asset_id,
            block_id=block.id, selected_by=principal.user.id)
        db.add(row)
    row.status=status; row.caption=caption; row.alt_text=alt_text
    if status in {"approved", "rejected"}:
        row.reviewed_by=principal.user.id; row.reviewed_at=datetime.now(timezone.utc)
    else:
        row.reviewed_by=None; row.reviewed_at=None
    _audit(db, principal, "textbook_topic_visual_asset.reviewed", "textbook_topic", topic.public_ref,
           {"assetRef": row.public_ref, "documentId": document_id, "status": status,
            "page": candidate.page})
    db.commit()
    return list_topic_visual_assets(db, textbook_ref, topic_ref, document_id)


def topic_launch_readiness(db: Session, textbook_ref: str, topic_ref: str,
                           student_id: str | None = None) -> TopicLaunchReadinessResponse:
    book = _book(db, textbook_ref)
    topic = _topic(db, book, topic_ref)
    group = db.get(TextbookGroup, topic.group_id)
    readiness = _topic_readiness(db, topic)
    sources = list_topic_sources(db, textbook_ref, topic_ref)
    primary = [source for source in sources if source.role == "primary"]
    published = db.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "published",
    ))
    course_only = course_enrolment.enabled()
    if course_only:
        covered = bool(published and book.status == "published" and group
                       and group.status == "published" and topic.status == "published")
    else:
        covered = bool(db.scalar(select(CurriculumPlanTopic.topic_id).join(
            CurriculumPlan, CurriculumPlan.id == CurriculumPlanTopic.plan_id,
        ).where(CurriculumPlan.status == "published", CurriculumPlan.textbook_id == book.id,
                CurriculumPlanTopic.topic_id == topic.id).limit(1)))
    chunks = db.scalars(select(RetrievalChunk).where(
        RetrievalChunk.topic_id == topic.id, RetrievalChunk.status == "active",
        RetrievalChunk.topic_content_version_id == (published.id if published else None),
    )).all()
    canonical_versions = {uuid.UUID(source.documentVersionId) for source in primary}
    latest_preflight = db.scalar(select(TopicRetrievalPreflight).where(
        TopicRetrievalPreflight.topic_id == topic.id,
        TopicRetrievalPreflight.content_version_id == (published.id if published else None),
    ).order_by(TopicRetrievalPreflight.created_at.desc()))
    retrieval_ok = bool(latest_preflight and latest_preflight.passed) and bool(chunks) and all(
        chunk.document_version_id in canonical_versions and chunk.page_number > 0 and bool(chunk.content.strip())
        for chunk in chunks
    ) and len({chunk.content_hash for chunk in chunks}) == len(chunks)
    generated_deck = db.scalar(select(FlashcardDeck).where(
        FlashcardDeck.topic_id == topic.id,
        FlashcardDeck.content_version_id == (published.id if published else None),
        FlashcardDeck.status.in_(("review", "released")),
    ).order_by(FlashcardDeck.created_at.desc()))
    released_deck = db.scalar(select(FlashcardDeck).where(
        FlashcardDeck.topic_id == topic.id,
        FlashcardDeck.content_version_id == (published.id if published else None),
        FlashcardDeck.status == "released",
    ).order_by(FlashcardDeck.released_at.desc()))
    student_ok = False
    student_message = "Choose a Student to verify topic access."
    if student_id:
        try:
            parsed_student = uuid.UUID(student_id)
            student = db.get(User, parsed_student)
            if not student or student.role != "student":
                student_message = "The selected Student account was not found."
            elif not student.is_active:
                student_message = "Activate the selected Student account before launch."
            else:
                coverage = curriculum_plans.student_coverage(db, parsed_student, topic.subject_id)
                student_ok = coverage.status == "ready" and topic.public_ref in {row.topicRef for row in coverage.coveredTopics}
                student_message = "The selected Student can access this topic." if student_ok else coverage.message
        except (ValueError, DomainError) as exc:
            student_message = exc.message if isinstance(exc, DomainError) else "The selected Student is invalid."
    extraction_ok = next((check["passed"] for check in readiness.checks
                          if check["code"] == "extraction_review"), False)
    checks = [
        {"code": "textbook_structure", "label": "Textbook structure", "passed": bool(group),
         "message": f"{group.code} · {group.title} owns {topic.code} · {topic.title}." if group else "Attach the topic to its textbook group.",
         "href": "/#units"},
        {"code": "source_selected", "label": "Source selected",
         "passed": len(primary) >= 1 and not any(source.duplicateOf for source in primary),
         "message": "Canonical primary source selected." if primary else "Choose a reviewed primary text source.",
         "href": "/#units"},
        {"code": "extraction_reviewed", "label": "Extraction reviewed", "passed": extraction_ok,
         "message": "All required primary-source reviews are complete." if extraction_ok else f"{readiness.unresolvedPageCount} pages and {readiness.unresolvedBlockCount} blocks remain.",
         "href": "/#library"},
        {"code": "topic_published", "label": "Topic published", "passed": bool(published),
         "message": f"Published content version {published.version_number}." if published else "Publish this topic independently.",
         "href": "/#units"},
        {"code": "coverage_active", "label": "Coverage active", "passed": covered,
         "message": (("The topic is published for this course and subject." if covered else "Publish this topic for the course.")
                     if course_only else ("The topic is in active published Grade/Term coverage." if covered else "Add the published topic to Grade & term coverage.")),
         "href": "/#coverage"},
        {"code": "student_eligible", "label": "Student eligible", "passed": student_ok,
         "message": student_message, "href": "/#accounts"},
        {"code": "retrieval_passed", "label": "Retrieval passed", "passed": retrieval_ok,
         "message": f"Passing preflight verified {len(chunks)} unique, page-cited canonical chunks." if retrieval_ok else "Run a passing retrieval preflight against the current published content version.",
         "href": "/#units"},
        {"code": "deck_generated", "label": "Deck generated", "passed": bool(generated_deck),
         "message": "A deck exists for the current topic content version." if generated_deck else "Generate a grounded flashcard deck.",
         "href": "/#flashcards"},
        {"code": "deck_released", "label": "Deck released", "passed": bool(released_deck),
         "message": "An Admin-reviewed deck is released." if released_deck else "Review every card and release the deck.",
         "href": "/#flashcards"},
        {"code": "student_access", "label": "Student access enabled", "passed": bool(released_deck and student_ok),
         "message": "The selected Student can use the released deck." if released_deck and student_ok else "Release the deck and verify the selected Student's topic access.",
         "href": "/#flashcards"},
    ]
    return TopicLaunchReadinessResponse(topicRef=topic.public_ref, topicTitle=topic.title,
        overallStatus="ready" if all(check["passed"] for check in checks) else "blocked", checks=checks)


def run_retrieval_preflight(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                            queries: list[str]) -> TopicRetrievalPreflightResponse:
    book = _book(db, textbook_ref)
    topic = _topic(db, book, topic_ref)
    content_version = db.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "published",
    ))
    if not content_version:
        raise DomainError("topic_content_not_published", "Publish the reviewed topic before running retrieval preflight.", 409)
    canonical_versions = set(db.scalars(select(TextbookTopicContentSource.document_version_id).where(
        TextbookTopicContentSource.content_version_id == content_version.id,
        TextbookTopicContentSource.role == "primary",
    )).all())
    if not canonical_versions:
        raise DomainError("canonical_topic_source_missing", "The published version has no canonical primary source.", 409)
    settings = get_settings()
    vectors = embed_texts(settings, queries)
    results = []
    active_chunks = db.scalars(select(RetrievalChunk).where(
        RetrievalChunk.topic_content_version_id == content_version.id,
        RetrievalChunk.status == "active",
    )).all()
    duplicate_hashes = {chunk.content_hash for chunk in active_chunks
                        if sum(other.content_hash == chunk.content_hash for other in active_chunks) > 1}
    for query, vector in zip(queries, vectors):
        distance = RetrievalChunk.embedding.cosine_distance(vector)
        row = db.execute(select(RetrievalChunk, distance.label("distance")).where(
            RetrievalChunk.topic_id == topic.id,
            RetrievalChunk.topic_content_version_id == content_version.id,
            RetrievalChunk.status == "active",
            RetrievalChunk.course_id == book.course_id,
            RetrievalChunk.subject_id == book.subject_id,
        ).order_by(distance).limit(1)).first()
        reasons = []
        chunk = row[0] if row else None
        if not chunk:
            reasons.append("No authorized published passage was found.")
        else:
            if chunk.document_version_id not in canonical_versions:
                reasons.append("The result is not from the canonical primary document version.")
            if chunk.page_number < 1 or not chunk.bounding_box:
                reasons.append("Exact page or bounding-box provenance is missing.")
            if chunk.content_hash in duplicate_hashes:
                reasons.append("Duplicate active retrieval passages exist in the published version.")
            if not chunk.content.strip():
                reasons.append("The result passage is empty.")
        passed = not reasons
        results.append({"query": query, "passed": passed, "reasons": reasons,
                        "documentVersionId": str(chunk.document_version_id) if chunk else None,
                        "page": chunk.page_number if chunk else None,
                        "passage": chunk.content[:500] if chunk else None,
                        "score": round(max(0.0, 1.0 - float(row.distance)), 4) if row else 0.0})
    preflight = TopicRetrievalPreflight(topic_id=topic.id, content_version_id=content_version.id,
        queries=queries, results=results, passed=all(result["passed"] for result in results),
        created_by=principal.user.id)
    db.add(preflight); db.flush()
    _audit(db, principal, "textbook_topic.retrieval_preflight_run", "textbook_topic", topic.public_ref,
           {"preflightRef": preflight.public_ref, "contentVersion": content_version.version_number,
            "passed": preflight.passed, "queryCount": len(queries)})
    db.commit(); db.refresh(preflight)
    return TopicRetrievalPreflightResponse(preflightRef=preflight.public_ref, topicRef=topic.public_ref,
        contentVersion=content_version.version_number, passed=preflight.passed, queries=queries,
        results=results, createdAt=preflight.created_at.isoformat())


def detach_topic_source(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                        document_id: str) -> list[TopicDocumentSourceResponse]:
    book = _book(db, textbook_ref)
    topic = _topic(db, book, topic_ref)
    try:
        parsed_document_id = uuid.UUID(document_id)
    except ValueError as exc:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404) from exc
    link = db.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
        TextbookTopicDocument.document_id == parsed_document_id,
    ).with_for_update())
    if not link:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404)
    historical_use = bool(db.scalar(select(TextbookTopicContentSource.content_version_id).join(
        TextbookTopicContentVersion,
        TextbookTopicContentVersion.id == TextbookTopicContentSource.content_version_id,
    ).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentSource.document_version_id == link.document_version_id,
    ).limit(1)))
    details = {"textbookRef": book.public_ref, "documentId": str(link.document_id),
               "documentVersionId": str(link.document_version_id), "role": link.role,
               "historicalPublishedUsePreserved": historical_use}
    db.delete(link)
    _audit(db, principal, "textbook_topic_document.detached", "textbook_topic", topic.public_ref, details)
    db.commit()
    return list_topic_sources(db, textbook_ref, topic_ref)


def move_topic_source(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                      document_id: str, target_topic_ref: str) -> list[TopicDocumentSourceResponse]:
    book = _book(db, textbook_ref)
    source_topic = _topic(db, book, topic_ref)
    target_topic = _topic(db, book, target_topic_ref)
    if source_topic.id == target_topic.id:
        raise DomainError("topic_source_move_same_topic", "Choose a different destination Topic.", 422)
    try:
        parsed_document_id = uuid.UUID(document_id)
    except ValueError as exc:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404) from exc
    link = db.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == source_topic.id,
        TextbookTopicDocument.document_id == parsed_document_id,
    ).with_for_update())
    if not link:
        raise DomainError("topic_source_not_found", "The topic source could not be found.", 404)
    dependency = db.scalar(select(TextbookTopicContentSource.document_version_id).join(
        TextbookTopicContentVersion,
        TextbookTopicContentVersion.id == TextbookTopicContentSource.content_version_id,
    ).where(
        TextbookTopicContentVersion.topic_id == source_topic.id,
        TextbookTopicContentSource.document_version_id == link.document_version_id,
    ).limit(1))
    retrieval = db.scalar(select(RetrievalChunk.id).where(
        RetrievalChunk.topic_id == source_topic.id,
        RetrievalChunk.document_version_id == link.document_version_id,
    ).limit(1))
    visual = db.scalar(select(TextbookTopicVisualAsset.id).where(
        TextbookTopicVisualAsset.topic_id == source_topic.id,
        TextbookTopicVisualAsset.document_version_id == link.document_version_id,
    ).limit(1))
    if dependency or retrieval or visual:
        raise DomainError("topic_source_move_blocked",
                          "This source already has published, retrieval or reviewed visual dependencies. Detach or supersede it through the protected publication workflow instead.", 409)
    duplicate = db.scalar(select(TextbookTopicDocument.document_version_id).where(
        TextbookTopicDocument.topic_id == target_topic.id,
        TextbookTopicDocument.document_version_id == link.document_version_id,
    ).limit(1))
    if duplicate:
        raise DomainError("topic_source_move_duplicate", "The destination Topic already contains this source.", 409)
    next_sequence = int(db.scalar(select(func.max(TextbookTopicDocument.sequence)).where(
        TextbookTopicDocument.topic_id == target_topic.id)) or 0) + 1
    document = db.get(Document, link.document_id)
    source_ref = source_topic.public_ref
    link.topic_id = target_topic.id
    link.sequence = next_sequence
    if document:
        metadata = dict(document.source_metadata or {})
        metadata.update({"textbookRef": book.public_ref, "topicRef": target_topic.public_ref})
        target_group = db.get(TextbookGroup, target_topic.group_id)
        if target_group:
            metadata["groupRef"] = target_group.public_ref
        document.source_metadata = metadata
    _audit(db, principal, "textbook_topic_document.moved", "textbook_topic", target_topic.public_ref,
           {"textbookRef": book.public_ref, "documentId": str(link.document_id),
            "documentVersionId": str(link.document_version_id), "fromTopicRef": source_ref,
            "toTopicRef": target_topic.public_ref})
    db.commit()
    return list_topic_sources(db, textbook_ref, target_topic_ref)


def _response(db: Session, book: Textbook) -> TextbookResponse:
    published_topic_ids = set(db.scalars(select(TextbookTopicContentVersion.topic_id).where(
        TextbookTopicContentVersion.status == "published",
    )).all())
    if course_enrolment.enabled():
        covered_topic_ids = {topic.id for topic, _ in curriculum_plans.published_course_topics(
            db, book.course_id, book.subject_id) if topic.textbook_id == book.id}
    else:
        covered_topic_ids = set(db.scalars(select(CurriculumPlanTopic.topic_id).join(
            CurriculumPlan, CurriculumPlan.id == CurriculumPlanTopic.plan_id,
        ).where(
            CurriculumPlan.course_id == book.course_id,
            CurriculumPlan.subject_id == book.subject_id,
            CurriculumPlan.textbook_id == book.id,
            CurriculumPlan.status == "published",
        )).all())
    groups = db.scalars(select(TextbookGroup).where(
        TextbookGroup.textbook_id == book.id, TextbookGroup.status != "archived",
    ).order_by(TextbookGroup.sequence, TextbookGroup.code)).all()
    group_responses = []
    for group in groups:
        topics = db.scalars(select(TextbookTopic).where(
            TextbookTopic.group_id == group.id, TextbookTopic.status != "archived",
        ).order_by(TextbookTopic.sequence, TextbookTopic.code)).all()
        topic_responses = []
        reviewed_topic_count = 0
        for topic in topics:
            references = _topic_references(db, topic.id)
            readiness = _topic_readiness(db, topic)
            extraction_review = next((check for check in readiness.checks if check["code"] == "extraction_review"), None)
            if readiness.primaryDocumentCount > 0 and extraction_review and extraction_review["passed"]:
                reviewed_topic_count += 1
            topic_responses.append(TopicResponse(
                topicRef=topic.public_ref, code=topic.code, title=topic.title, sequence=topic.sequence,
                syllabusRef=topic.syllabus_ref, description=topic.description, status=topic.status,
                documentCount=references["documents"], removable=not any(references.values()),
                content=readiness,
            ))
        topic_ids = {topic.id for topic in topics}
        group_published_ids = topic_ids & published_topic_ids
        group_responses.append(GroupResponse(
            groupRef=group.public_ref, code=group.code, title=group.title, summary=group.summary,
            sequence=group.sequence, status=group.status, topics=topic_responses,
            removable=not topics,
            totalTopicCount=len(topics), reviewedTopicCount=reviewed_topic_count,
            publishedTopicCount=len(group_published_ids),
            studentEligibleTopicCount=len(group_published_ids & covered_topic_ids),
        ))
    return TextbookResponse(
        textbookRef=book.public_ref, courseId=book.course_id, subjectId=book.subject_id,
        title=book.title, edition=book.edition, publisher=book.publisher,
        groupLabel=book.group_label, groupDisplayLabel="Unit" if book.group_label == "unit" else "Module",
        status=book.status, structureVersion=_structure_version(db, book.id), groups=group_responses,
    )


def _audit(db: Session, principal: Principal, action: str, target_type: str, target_id: str, data: dict) -> None:
    db.add(AuditEvent(actor_id=principal.user.id, action=action, target_type=target_type,
                      target_id=target_id, event_data=data))


def _mark_draft(book: Textbook) -> None:
    if book.status == "published":
        book.status = "draft"
        book.published_by = None
        book.published_at = None


def list_textbooks(db: Session) -> TextbookListResponse:
    rows = db.scalars(select(Textbook).where(Textbook.status != "archived").order_by(
        Textbook.subject_id, Textbook.title, Textbook.edition,
    )).all()
    return TextbookListResponse(textbooks=[_response(db, row) for row in rows])


def get_textbook(db: Session, textbook_ref: str) -> TextbookResponse:
    return _response(db, _book(db, textbook_ref))


def get_topic_quality(db: Session, textbook_ref: str, topic_ref: str) -> dict:
    book = _book(db, textbook_ref)
    return topic_quality.report(db, _topic(db, book, topic_ref))


def create_textbook(db: Session, principal: Principal, payload: TextbookCreateRequest) -> TextbookResponse:
    course = db.get(Course, payload.courseId)
    if course_enrolment.enabled():
        course_enrolment.validate(db, payload.courseId, {payload.subjectId})
    elif not course or not course.phase1_active:
        raise DomainError("inactive_course", "Only the active iGCSE course can receive textbooks.", 422)
    if not db.get(Subject, payload.subjectId):
        raise DomainError("subject_not_found", "Choose a supported iGCSE subject.", 422)
    duplicate = db.scalar(select(Textbook).where(
        Textbook.course_id == payload.courseId, Textbook.subject_id == payload.subjectId,
        func.lower(Textbook.title) == payload.title.lower(), func.lower(Textbook.edition) == payload.edition.lower(),
    ))
    if duplicate:
        raise DomainError("duplicate_textbook_edition", "This textbook edition already exists.", 409)
    row = Textbook(course_id=payload.courseId, subject_id=payload.subjectId, title=payload.title,
                   edition=payload.edition, publisher=payload.publisher, group_label=payload.groupLabel,
                   created_by=principal.user.id)
    db.add(row); db.flush()
    _audit(db, principal, "textbook.created", "textbook", row.public_ref,
           {"subjectId": row.subject_id, "groupLabel": row.group_label})
    db.commit(); db.refresh(row)
    return _response(db, row)


def update_textbook(db: Session, principal: Principal, textbook_ref: str, payload: TextbookUpdateRequest) -> TextbookResponse:
    row = _book(db, textbook_ref)
    duplicate = db.scalar(select(Textbook).where(
        Textbook.id != row.id, Textbook.course_id == row.course_id, Textbook.subject_id == row.subject_id,
        func.lower(Textbook.title) == payload.title.lower(), func.lower(Textbook.edition) == payload.edition.lower(),
    ))
    if duplicate:
        raise DomainError("duplicate_textbook_edition", "This textbook edition already exists.", 409)
    before = {"title": row.title, "edition": row.edition, "publisher": row.publisher, "groupLabel": row.group_label}
    _mark_draft(row)
    row.title, row.edition, row.publisher, row.group_label = payload.title, payload.edition, payload.publisher, payload.groupLabel
    _audit(db, principal, "textbook.updated", "textbook", row.public_ref, {"before": before})
    db.commit(); db.refresh(row)
    return _response(db, row)


def archive_textbook(db: Session, principal: Principal, textbook_ref: str) -> TextbookResponse:
    row = _book(db, textbook_ref)
    row.status = "archived"; row.archived_at = datetime.now(timezone.utc)
    _audit(db, principal, "textbook.archived", "textbook", row.public_ref, {})
    db.commit(); db.refresh(row)
    return _response(db, row)


def save_group(db: Session, principal: Principal, textbook_ref: str, payload: GroupSaveRequest,
               group_ref: str | None = None) -> TextbookResponse:
    book = _book(db, textbook_ref)
    row = _group(db, book, group_ref) if group_ref else TextbookGroup(textbook_id=book.id)
    duplicate = db.scalar(select(TextbookGroup).where(
        TextbookGroup.textbook_id == book.id, TextbookGroup.id != row.id,
        ((func.lower(TextbookGroup.code) == payload.code.lower()) | (TextbookGroup.sequence == payload.sequence)),
        TextbookGroup.status != "archived",
    ))
    if duplicate:
        raise DomainError("duplicate_textbook_group", "Group code and order must be unique within the textbook.", 409)
    _mark_draft(book)
    row.code, row.title, row.summary, row.sequence, row.status = payload.code, payload.title, payload.summary, payload.sequence, "draft"
    db.add(row); db.flush()
    _audit(db, principal, "textbook_group.saved", "textbook_group", row.public_ref, {"textbookRef": book.public_ref})
    db.commit()
    return _response(db, book)


def remove_group(db: Session, principal: Principal, textbook_ref: str, group_ref: str) -> TextbookResponse:
    book = _book(db, textbook_ref); row = _group(db, book, group_ref)
    topics = db.scalar(select(func.count()).select_from(TextbookTopic).where(
        TextbookTopic.group_id == row.id, TextbookTopic.status != "archived",
    )) or 0
    if topics:
        raise DomainError("textbook_group_not_empty", "Remove or archive this group's topics first.", 409)
    _mark_draft(book)
    db.delete(row)
    _audit(db, principal, "textbook_group.removed", "textbook_group", row.public_ref, {"archived": False})
    db.commit()
    return _response(db, book)


def reorder_groups(db: Session, principal: Principal, textbook_ref: str, payload: ReorderRequest) -> TextbookResponse:
    book = _book(db, textbook_ref)
    rows = db.scalars(select(TextbookGroup).where(
        TextbookGroup.textbook_id == book.id, TextbookGroup.status != "archived",
    )).all()
    if set(payload.refs) != {row.public_ref for row in rows}:
        raise DomainError("invalid_group_order", "Include every active group exactly once.", 422)
    _mark_draft(book)
    # Move through a disjoint temporary range so database uniqueness remains valid while swapping rows.
    for offset, row in enumerate(rows, 1):
        row.sequence = 10_000 + offset
    db.flush()
    for sequence, ref in enumerate(payload.refs, 1):
        next(row for row in rows if row.public_ref == ref).sequence = sequence
    _audit(db, principal, "textbook_groups.reordered", "textbook", book.public_ref, {"groupRefs": payload.refs})
    db.commit()
    return _response(db, book)


def save_topic(db: Session, principal: Principal, textbook_ref: str, group_ref: str, payload: TopicSaveRequest,
               topic_ref: str | None = None) -> TextbookResponse:
    book = _book(db, textbook_ref); group = _group(db, book, group_ref)
    row = _topic(db, book, topic_ref) if topic_ref else TextbookTopic(
        textbook_id=book.id, group_id=group.id, course_id=book.course_id, subject_id=book.subject_id,
    )
    if topic_ref and row.group_id != group.id:
        raise DomainError("topic_group_mismatch", "The topic does not belong to this group.", 409)
    code_duplicate = db.scalar(select(TextbookTopic).where(
        TextbookTopic.textbook_id == book.id, TextbookTopic.id != row.id,
        func.lower(TextbookTopic.code) == payload.code.lower(), TextbookTopic.status != "archived",
    ))
    order_duplicate = db.scalar(select(TextbookTopic).where(
        TextbookTopic.group_id == group.id, TextbookTopic.id != row.id,
        TextbookTopic.sequence == payload.sequence, TextbookTopic.status != "archived",
    ))
    if code_duplicate or order_duplicate:
        raise DomainError("duplicate_textbook_topic", "Topic code must be unique in the textbook and order unique in its group.", 409)
    _mark_draft(book)
    row.code, row.title, row.sequence = payload.code, payload.title, payload.sequence
    row.syllabus_ref, row.description, row.status = payload.syllabusRef, payload.description, "draft"
    db.add(row); db.flush()
    _audit(db, principal, "textbook_topic.saved", "textbook_topic", row.public_ref,
           {"textbookRef": book.public_ref, "groupRef": group.public_ref})
    db.commit()
    return _response(db, book)


def remove_topic(db: Session, principal: Principal, textbook_ref: str, topic_ref: str) -> TextbookResponse:
    book = _book(db, textbook_ref); row = _topic(db, book, topic_ref)
    references = _topic_references(db, row.id)
    if any(references.values()):
        raise DomainError("textbook_topic_in_use", "This topic is referenced and cannot be removed.", 409,
                          [{"references": references}])
    _mark_draft(book)
    db.delete(row)
    _audit(db, principal, "textbook_topic.removed", "textbook_topic", row.public_ref, {"archived": False})
    db.commit()
    return _response(db, book)


def reorder_topics(db: Session, principal: Principal, textbook_ref: str, group_ref: str,
                   payload: ReorderRequest) -> TextbookResponse:
    book = _book(db, textbook_ref); group = _group(db, book, group_ref)
    rows = db.scalars(select(TextbookTopic).where(
        TextbookTopic.group_id == group.id, TextbookTopic.status != "archived",
    )).all()
    if set(payload.refs) != {row.public_ref for row in rows}:
        raise DomainError("invalid_topic_order", "Include every active topic in this group exactly once.", 422)
    _mark_draft(book)
    for offset, row in enumerate(rows, 1):
        row.sequence = 10_000 + offset
    db.flush()
    for sequence, ref in enumerate(payload.refs, 1):
        next(row for row in rows if row.public_ref == ref).sequence = sequence
    _audit(db, principal, "textbook_topics.reordered", "textbook_group", group.public_ref, {"topicRefs": payload.refs})
    db.commit()
    return _response(db, book)


def publish_structure(db: Session, principal: Principal, textbook_ref: str,
                      confirmation: PublishStructureRequest) -> TextbookResponse:
    book = _book(db, textbook_ref)
    if not all((confirmation.confirmCourse, confirmation.confirmSubject,
                confirmation.confirmEdition, confirmation.confirmStructure)):
        raise DomainError("textbook_structure_confirmation_required", "Confirm the textbook identity and complete structure.", 422)
    groups = db.scalars(select(TextbookGroup).where(
        TextbookGroup.textbook_id == book.id, TextbookGroup.status != "archived",
    ).order_by(TextbookGroup.sequence)).all()
    if not groups:
        raise DomainError("textbook_groups_required", "Add at least one Unit or Module before publishing.", 409)
    snapshot_groups = []
    for group in groups:
        topics = db.scalars(select(TextbookTopic).where(
            TextbookTopic.group_id == group.id, TextbookTopic.status != "archived",
        ).order_by(TextbookTopic.sequence)).all()
        if not topics:
            raise DomainError("textbook_topics_required", f"{group.code} must contain at least one topic.", 409)
        snapshot_groups.append({"groupRef": group.public_ref, "code": group.code, "title": group.title,
                                "summary": group.summary, "sequence": group.sequence,
                                "topics": [{"topicRef": topic.public_ref, "code": topic.code, "title": topic.title,
                                            "sequence": topic.sequence, "syllabusRef": topic.syllabus_ref,
                                            "description": topic.description} for topic in topics]})
        group.status = "published"
        for topic in topics: topic.status = "published"
    version = _structure_version(db, book.id) + 1
    now = datetime.now(timezone.utc)
    db.add(TextbookStructureVersion(textbook_id=book.id, version_number=version,
                                    snapshot={"textbookRef": book.public_ref, "courseId": book.course_id,
                                              "subjectId": book.subject_id, "title": book.title,
                                              "edition": book.edition, "publisher": book.publisher,
                                              "groupLabel": book.group_label, "groups": snapshot_groups},
                                    published_by=principal.user.id, published_at=now))
    book.status = "published"; book.published_by = principal.user.id; book.published_at = now
    _audit(db, principal, "textbook_structure.published", "textbook", book.public_ref,
           {"versionNumber": version, "groupCount": len(groups),
            "topicCount": sum(len(group["topics"]) for group in snapshot_groups)})
    db.commit(); db.refresh(book)
    return _response(db, book)


def upload_topic_part(db: Session, storage: ObjectStorage, queue: DocumentQueue, principal: Principal,
                      textbook_ref: str, topic_ref: str, *, content: bytes, filename: str,
                      content_type: str, role: str, printed_start_page: str | None,
                      printed_end_page: str | None, idempotency_key: str) -> DocumentUploadResponse:
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    if role not in {"primary", "supporting", "reference", "visual_reference"}:
        raise DomainError("invalid_topic_document_role", "Choose primary, supporting, reference or visual reference.", 422)
    scoped_key = f"topic-part:{topic.public_ref}:{idempotency_key.strip()}"
    response = documents.upload_document(
        db, storage, queue, principal, content=content, filename=filename, content_type=content_type,
        kind=DocumentType.TEXTBOOK, course_id=book.course_id, subject_id=book.subject_id,
        title=PurePath(filename).stem, edition=book.edition, publication_year=None,
        exam_session=None, component=None, variant=None, source_document_id=None,
        publisher=book.publisher, isbn=None, source_url=None, upload_request_key=scoped_key,
        extra_metadata={"textbookRef": book.public_ref, "groupRef": db.get(TextbookGroup, topic.group_id).public_ref,
                        "topicRef": topic.public_ref, "documentRole": role},
    )
    version_id = uuid.UUID(response.document.versionId)
    existing = db.scalar(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id, TextbookTopicDocument.document_version_id == version_id,
    ))
    if not existing:
        sequence = int(db.scalar(select(func.max(TextbookTopicDocument.sequence)).where(
            TextbookTopicDocument.topic_id == topic.id,
        )) or 0) + 1
        db.add(TextbookTopicDocument(
            topic_id=topic.id, document_version_id=version_id,
            document_id=uuid.UUID(response.document.id), role=role, sequence=sequence,
            printed_start_page=(printed_start_page or "").strip() or None,
            printed_end_page=(printed_end_page or "").strip() or None,
            review_status="processing", created_by=principal.user.id,
        ))
        _audit(db, principal, "textbook_topic_document.attached", "textbook_topic", topic.public_ref,
               {"textbookRef": book.public_ref, "documentId": response.document.id, "role": role})
        db.commit()
    return response


def upload_topic_parts_batch(db: Session, storage: ObjectStorage, queue: DocumentQueue,
                             principal: Principal, textbook_ref: str, topic_ref: str,
                             payload: TopicPartBatchRequest) -> list[DocumentUploadResponse]:
    decoded = []
    for item in payload.items:
        try:
            content = base64.b64decode(item.contentBase64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise DomainError("invalid_base64_document", f"{item.filename} is not valid encoded file data.", 422) from exc
        decoded.append((item, content))
    if sum(len(content) for _, content in decoded) > documents.settings.max_document_bytes * 5:
        raise DomainError("batch_too_large", "The batch exceeds the five-document upload size limit.", 413)
    return [upload_topic_part(
        db, storage, queue, principal, textbook_ref, topic_ref, content=content,
        filename=item.filename, content_type=item.contentType, role=item.role,
        printed_start_page=item.printedStartPage, printed_end_page=item.printedEndPage,
        idempotency_key=item.idempotencyKey,
    ) for item, content in decoded]


def suggest_topics(db: Session, textbook_ref: str, filenames: list[str]) -> list[TopicPartSuggestion]:
    book = _book(db, textbook_ref)
    topics = db.scalars(select(TextbookTopic).where(
        TextbookTopic.textbook_id == book.id, TextbookTopic.status != "archived",
    )).all()
    suggestions = []
    for filename in filenames:
        normalized = re.sub(r"[^a-z0-9]+", " ", PurePath(filename).stem.lower()).strip()
        ranked = []
        for topic in topics:
            code = re.sub(r"[^a-z0-9]+", " ", topic.code.lower()).strip()
            title = re.sub(r"[^a-z0-9]+", " ", topic.title.lower()).strip()
            score = 1.0 if code and re.search(rf"(?:^| ){re.escape(code)}(?: |$)", normalized) else (
                0.8 if title and title in normalized else 0.0)
            ranked.append((score, topic))
        score, topic = max(ranked, key=lambda row: row[0], default=(0.0, None))
        suggestions.append(TopicPartSuggestion(filename=filename,
            suggestedTopicRef=topic.public_ref if topic and score else None,
            suggestedTopicCode=topic.code if topic and score else None, confidence=score))
    return suggestions


def publish_topic_content(db: Session, principal: Principal, textbook_ref: str, topic_ref: str,
                          confirmation: PublishTopicContentRequest) -> TextbookResponse:
    if not all((confirmation.confirmSources, confirmation.confirmExtraction, confirmation.confirmTopic)):
        raise DomainError("topic_publication_confirmation_required",
                          "Confirm the topic, reviewed sources and extraction before publishing.", 422)
    book = _book(db, textbook_ref); topic = _topic(db, book, topic_ref)
    readiness = _topic_readiness(db, topic)
    if not readiness.ready:
        raise DomainError("topic_content_not_ready", "Resolve every topic readiness check before publishing.", 409,
                          [check for check in readiness.checks if not check["passed"]])
    duplicates = [source for source in list_topic_sources(db, textbook_ref, topic_ref)
                  if source.role == "primary" and source.duplicateOf]
    if duplicates:
        raise DomainError("duplicate_primary_topic_sources",
                          "Choose one canonical primary source before publishing duplicate textbook text.", 409,
                          [{"filename": source.filename, "duplicates": source.duplicateOf} for source in duplicates])
    links = db.scalars(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
        TextbookTopicDocument.role != "visual_reference",
        TextbookTopicDocument.review_status.in_(("ready", "published")),
    ).order_by(TextbookTopicDocument.sequence).with_for_update()).all()
    source_manifest = []
    text_source_manifest = []
    blocks_to_index = []
    for link in links:
        document = db.get(Document, link.document_id); version = db.get(DocumentVersion, link.document_version_id)
        job = db.scalar(select(DocumentJob).where(DocumentJob.document_version_id == version.id,
                                                   DocumentJob.status.in_(("completed", "needs_review"))).order_by(
            DocumentJob.completed_at.desc().nullslast()))
        if not document or not version or not job:
            raise DomainError("topic_source_unavailable", "A reviewed topic source is unavailable.", 409)
        pages = db.scalars(select(DocumentPage).where(DocumentPage.document_version_id == version.id)).all()
        blocks = db.scalars(select(DocumentBlock).where(
            DocumentBlock.document_version_id == version.id, DocumentBlock.needs_review.is_(False),
        ).order_by(DocumentBlock.page_id, DocumentBlock.sequence_number)).all()
        page_map = {page.id: page for page in pages}
        digest = hashlib.sha256("\n".join(
            f"{block.id}:{block.sequence_number}:{block.block_kind}:{block.text}:{block.latex or ''}:{json.dumps(block.block_metadata.get('scientificContent'), sort_keys=True)}"
            for block in blocks).encode()).hexdigest()
        text_source_manifest.append({"documentId": str(document.id), "documentVersionId": str(version.id),
                                "documentVersion": version.version_number, "checksum": version.sha256,
                                "role": link.role, "sequence": link.sequence,
                                "extractionVersion": job.extraction_version, "reviewedContentHash": digest,
                                "pages": [{"pageNumber": page.page_number,
                                           "printedPageLabel": page.printed_page_label,
                                           "reviewedBlockCount": sum(block.page_id == page.id for block in blocks)}
                                          for page in sorted(pages, key=lambda item: item.page_number)]})
        # Supporting documents remain part of the immutable publication manifest,
        # but retrieval must be built from the single canonical primary text.  If
        # supporting text is indexed as well, the same passage can be returned
        # twice and the preflight can select a non-canonical document.
        if link.role != "primary":
            continue
        for block in blocks:
            page = page_map.get(block.page_id)
            if page and (block.text.strip() or block.latex):
                blocks_to_index.append((document, version, page, block))
    source_manifest.extend(text_source_manifest)
    approved_visuals = db.scalars(select(TextbookTopicVisualAsset).where(
        TextbookTopicVisualAsset.topic_id == topic.id,
        TextbookTopicVisualAsset.status == "approved")).all()
    visual_reference_links = db.scalars(select(TextbookTopicDocument).where(
        TextbookTopicDocument.topic_id == topic.id,
        TextbookTopicDocument.role == "visual_reference",
    ).order_by(TextbookTopicDocument.sequence)).all()
    visual_document_versions = {link.document_version_id: link for link in visual_reference_links}
    visual_manifest = []
    for selected in approved_visuals:
        asset = db.get(DocumentAsset, selected.document_asset_id)
        block = db.get(DocumentBlock, selected.block_id)
        page = db.get(DocumentPage, block.page_id) if block else None
        version = db.get(DocumentVersion, selected.document_version_id)
        link = db.scalar(select(TextbookTopicDocument).where(
            TextbookTopicDocument.topic_id == topic.id,
            TextbookTopicDocument.document_version_id == selected.document_version_id))
        if not asset or not block or not page or not version or not link:
            raise DomainError("topic_visual_source_unavailable", "A selected visual asset is unavailable.", 409)
        visual_document_versions[selected.document_version_id] = link
        visual_manifest.append({"assetRef": selected.public_ref, "documentId": str(link.document_id),
            "documentVersionId": str(version.id), "documentAssetId": str(asset.id),
            "checksum": asset.sha256, "kind": block.block_kind, "pageNumber": page.page_number,
            "printedPageLabel": page.printed_page_label, "boundingBox": block.bounding_box,
            "caption": selected.caption, "altText": selected.alt_text})
    for version_id, link in visual_document_versions.items():
        version = db.get(DocumentVersion, version_id)
        job = db.scalar(select(DocumentJob).where(
            DocumentJob.document_version_id == version_id,
            DocumentJob.status.in_(("completed", "needs_review"))).order_by(
            DocumentJob.completed_at.desc().nullslast()))
        existing_manifest = next((row for row in source_manifest
            if row["documentVersionId"] == str(version_id)), None)
        visual_refs = [row["assetRef"] for row in visual_manifest
                       if row["documentVersionId"] == str(version_id)]
        visual_hash = hashlib.sha256("|".join(
            [*(f"page:{page.page_number}:{page.printed_page_label or ''}" for page in db.scalars(
                select(DocumentPage).where(DocumentPage.document_version_id == version_id)
                .order_by(DocumentPage.page_number)).all()),
             *(f"{row.public_ref}:{row.status}:{row.caption}:{row.alt_text}"
               for row in sorted((item for item in approved_visuals
                   if item.document_version_id == version_id), key=lambda item: item.public_ref))]
        ).encode()).hexdigest()
        if existing_manifest:
            existing_manifest["visualAssetRefs"] = visual_refs
            existing_manifest["reviewedVisualHash"] = visual_hash
        else:
            source_manifest.append({"documentId": str(link.document_id),
                "documentVersionId": str(version_id), "documentVersion": version.version_number,
                "checksum": version.sha256, "role": link.role, "sequence": link.sequence,
                "extractionVersion": job.extraction_version if job else "",
                "reviewedContentHash": visual_hash, "visualAssetRefs": visual_refs})
    if not blocks_to_index:
        raise DomainError("topic_content_empty", "The reviewed sources contain no publishable text or formulae.", 409)
    unique_blocks = []
    indexed_hashes: set[str] = set()
    for row in blocks_to_index:
        block = row[3]
        content = block.text.strip() or block.latex or ""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        if content_hash in indexed_hashes:
            continue
        indexed_hashes.add(content_hash)
        unique_blocks.append(row)
    blocks_to_index = unique_blocks
    prior = db.scalar(select(TextbookTopicContentVersion).where(
        TextbookTopicContentVersion.topic_id == topic.id,
        TextbookTopicContentVersion.status == "published",
    ).with_for_update())
    now = datetime.now(timezone.utc)
    next_version = (prior.version_number + 1) if prior else 1
    if prior:
        prior.status = "superseded"; prior.superseded_at = now
        db.execute(RetrievalChunk.__table__.update().where(
            RetrievalChunk.topic_content_version_id == prior.id, RetrievalChunk.status == "active",
        ).values(status="superseded", superseded_at=now))
    content_version = TextbookTopicContentVersion(
        topic_id=topic.id, version_number=next_version, status="published", source_manifest=source_manifest,
        extraction_manifest={"blockCount": len(blocks_to_index), "averageConfidence": readiness.averageConfidence,
                             "unresolvedPageCount": 0, "unresolvedBlockCount": 0,
                             "visualAssets": visual_manifest},
        published_by=principal.user.id, published_at=now,
    )
    db.add(content_version); db.flush()
    for link, manifest in zip(links, text_source_manifest):
        db.add(TextbookTopicContentSource(content_version_id=content_version.id,
            document_version_id=link.document_version_id, role=link.role,
            extraction_version=manifest["extractionVersion"]))
        link.review_status = "published"
        document = db.get(Document, link.document_id)
        if document: document.review_state = "published"
    text_version_ids = {link.document_version_id for link in links}
    for version_id, link in visual_document_versions.items():
        if version_id in text_version_ids:
            continue
        manifest = next(row for row in source_manifest if row["documentVersionId"] == str(version_id))
        db.add(TextbookTopicContentSource(content_version_id=content_version.id,
            document_version_id=version_id, role=link.role,
            extraction_version=manifest["extractionVersion"]))
    settings = get_settings(); embeddings = embed_texts(settings, [block.text or block.latex or "" for _, _, _, block in blocks_to_index])
    for ordinal, ((document, version, page, block), embedding) in enumerate(zip(blocks_to_index, embeddings), 1):
        content = block.text.strip() or block.latex or ""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        db.add(RetrievalChunk(document_id=document.id, document_version_id=version.id,
            official_material_version_id=None,
            group_id=topic.group_id, topic_id=topic.id, topic_content_version_id=content_version.id,
            course_id=topic.course_id, subject_id=topic.subject_id, source_type="textbook_section",
            source_item_id=block.id, source_ordinal=ordinal, content=content, page_number=page.page_number,
            bounding_box=block.bounding_box, source_asset_id=block.source_asset_id or page.render_asset_id,
            content_hash=content_hash, embedding_model=settings.embedding_model,
            embedding_version=next_version, embedding=embedding, status="active"))
    _audit(db, principal, "textbook_topic_content.published", "textbook_topic", topic.public_ref,
           {"textbookRef": book.public_ref, "contentVersion": next_version,
            "sourceCount": len(source_manifest), "chunkCount": len(indexed_hashes),
            "visualAssetCount": len(visual_manifest)})
    db.commit()
    return _response(db, book)
