"""Admin review and accounting for platform-funded Practice help."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import DomainError
from app.models import AIInvocation, AuditEvent, OfficialPaperReviewQuestion, SharedPracticeDelivery, SharedPracticeHelp, StudentCoinEvent, TutorPaperRelease, User
from app.permissions import require_csrf_roles, require_roles
from app.security import Principal
from app.services.shared_practice_help import month_of, split, stalled
from app.services.tutor_personality import reject_generated_visuals

router = APIRouter(prefix="/admin", tags=["shared practice help"])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[Principal, Depends(require_roles("admin"))]
AdminWrite = Annotated[Principal, Depends(require_csrf_roles("admin"))]


class SharedHelpReview(BaseModel):
    action: Literal["retire", "replace"]
    reason: str = Field(min_length=1, max_length=1000)
    response: str | None = Field(None, min_length=1, max_length=2400)


def detail(db, entry):
    invocation = db.get(AIInvocation, entry.invocation_id) if entry.invocation_id else None
    deliveries = db.scalar(select(func.count()).select_from(SharedPracticeDelivery).where(
        SharedPracticeDelivery.help_id == entry.id))
    release = db.get(TutorPaperRelease, entry.release_id)
    return dict(id=entry.id, releaseId=entry.release_id, revision=release.revision if release else None,
                partLabel=release.part_label if release else None, action=entry.action, status="interrupted" if stalled(entry) else entry.status,
                response=entry.response, active=entry.active, createdAt=entry.created_at,
                model=invocation.model if invocation else None, policy=entry.inputs["policy"], deliveries=deliveries)


@router.get("/practice-help")
def list_help(db: DB, _: Admin, release: UUID | None = None, paper: UUID | None = None,
              question: UUID | None = None, number: str | None = None, action: str | None = None, status: str | None = None,
              model: str | None = None, page: int = Query(1, ge=1)):
    stmt = select(SharedPracticeHelp).join(TutorPaperRelease, TutorPaperRelease.id == SharedPracticeHelp.release_id)
    for column, value in ((SharedPracticeHelp.release_id, release), (TutorPaperRelease.question_id, question),
                          (TutorPaperRelease.snapshot["paperId"].as_string(), str(paper) if paper else None),
                          (SharedPracticeHelp.action, action), (SharedPracticeHelp.status, status)):
        if value is not None:
            stmt = stmt.where(column == value)
    if number:
        stmt = stmt.join(OfficialPaperReviewQuestion, OfficialPaperReviewQuestion.id == TutorPaperRelease.question_id)
        stmt = stmt.where(OfficialPaperReviewQuestion.number == number)
    if model:
        stmt = stmt.join(AIInvocation, AIInvocation.id == SharedPracticeHelp.invocation_id).where(AIInvocation.model == model)
    return [detail(db, entry) for entry in db.scalars(stmt.order_by(
        SharedPracticeHelp.created_at.desc(), SharedPracticeHelp.id.desc()).offset((page - 1) * 25).limit(25))]


@router.get("/practice-help/{entry_id}")
def read_help(entry_id: UUID, db: DB, _: Admin):
    entry = db.get(SharedPracticeHelp, entry_id)
    if not entry:
        raise DomainError("practice_help_missing", "Saved Practice help was not found.", 404)
    return {**detail(db, entry), "inputs": entry.inputs}


@router.patch("/practice-help/{entry_id}")
def review_help(entry_id: UUID, payload: SharedHelpReview, db: DB, principal: AdminWrite):
    entry = db.get(SharedPracticeHelp, entry_id, with_for_update=True)
    if not entry or not entry.active or (entry.status == "generating" and not stalled(entry)):
        raise DomainError("practice_help_unavailable", "This entry cannot be changed now.", 409)
    if not payload.reason.strip():
        raise DomainError("practice_help_reason_required", "Enter a reason.", 422)
    if payload.action == "replace":
        if not payload.response or not payload.response.strip():
            raise DomainError("practice_help_response_required", "Enter the replacement response.", 422)
        reject_generated_visuals(payload.response)
    entry.active = False
    db.flush()
    if payload.action == "replace":
        db.add(SharedPracticeHelp(fingerprint=entry.fingerprint, release_id=entry.release_id, action=entry.action,
            inputs=entry.inputs, status="edited", active=True, response=payload.response.strip()))
    db.add(AuditEvent(actor_id=principal.user.id, action=f"practice_help.{payload.action}",
                      target_type="practice_help", target_id=str(entry.id), event_data={"reason": payload.reason.strip()}))
    db.commit()
    return {"saved": True}


def rate(usd, coins):
    return str(usd * 10000 / coins) if coins else None


def figures(coins, direct, shared):
    return dict(coins=coins, directUsd=str(direct), sharedUsd=str(shared), combinedUsd=str(direct + shared),
                directRate=rate(direct, coins), sharedRate=rate(shared, coins), combinedRate=rate(direct + shared, coins))


@router.get("/ai-coins/monthly-costs")
def monthly_costs(db: DB, _: Admin, period: str = Query("current", pattern=r"^(current|all|[0-9]{4}-(0[1-9]|1[0-2]))$")):
    current = month_of(datetime.now(timezone.utc))
    selected = current if period == "current" else period
    months = {current}
    coins, direct, shared = defaultdict(int), defaultdict(Decimal), defaultdict(Decimal)
    provider = unattributed = shared_total = Decimal(0)
    unknown = 0
    provisional = False
    direct_by_operation = defaultdict(Decimal)
    debits = {}
    for event in db.scalars(select(StudentCoinEvent).where(StudentCoinEvent.kind == "debit")):
        month = month_of(event.created_at)
        months.add(month)
        if selected in ("all", month):
            coins[event.student_id] -= event.coins
            debits[event.student_id, event.operation] = True
    for call in db.scalars(select(AIInvocation).where(AIInvocation.status.in_(("completed", "failed")))):
        month = month_of(call.created_at)
        months.add(month)
        raw = call.request_metadata.get("estimatedUsd")
        if selected in ("all", month):
            if raw is None:
                unknown += 1
            else:
                provider += Decimal(raw)
        key = call.actor_id, call.request_metadata.get("operationRef")
        if raw is not None and key in debits:
            direct_by_operation[key] += Decimal(raw)
    for (student, _), value in direct_by_operation.items():
        direct[student] += value
    for entry in db.scalars(select(SharedPracticeHelp).where(SharedPracticeHelp.invocation_id.is_not(None))):
        invocation = db.get(AIInvocation, entry.invocation_id)
        raw = invocation.request_metadata.get("estimatedUsd")
        allocations = split(db, entry) if entry.first_month else []
        if raw is not None and not allocations and selected in ("all", month_of(invocation.created_at)):
            unattributed += Decimal(raw)
        if entry.first_month:
            months.add(entry.first_month)
        if entry.first_month and selected in ("all", entry.first_month):
            provisional = provisional or (bool(allocations) and not entry.closed)
            for student, cost in allocations:
                shared_total += cost
                if student is not None:
                    shared[student] += cost
    learners = db.scalars(select(User).where(User.role == "student").order_by(User.display_name))
    overall = figures(sum(coins.values()), sum(direct.values(), Decimal(0)), shared_total)
    return {"period": selected, "months": sorted(months, reverse=True),
            "provisional": provisional or selected in ("all", current),
            "providerUsd": str(provider), "unallocatedSharedUsd": str(unattributed),
            "providerRate": rate(provider, overall["coins"]), "unknownCosts": unknown,
            "overall": overall,
            "students": [{"studentRef": user.public_ref, "name": user.display_name,
                **figures(coins[user.id], direct[user.id], shared[user.id])} for user in learners]}
