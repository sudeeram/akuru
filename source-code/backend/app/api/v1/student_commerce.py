from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.errors import DomainError
from app.models import AIInvocation, AIProviderAttempt, AuditEvent, StudentCoinEvent, StudentFeatureAudience, StudentProfile, StudentRollout, StudentSubject, User
from app.permissions import require_csrf_roles, require_roles
from app.security import Principal
from app.services import course_enrolment, student_coins, student_rollout

router = APIRouter(tags=["student commerce"])
DB = Annotated[Session, Depends(get_db)]
Staff = Annotated[Principal, Depends(require_roles("admin", "operator"))]
StaffWrite = Annotated[Principal, Depends(require_csrf_roles("admin", "operator"))]
Admin = Annotated[Principal, Depends(require_roles("admin"))]
AdminWrite = Annotated[Principal, Depends(require_csrf_roles("admin"))]
Student = Annotated[Principal, Depends(require_roles("student"))]


class Allocation(BaseModel):
    requestId: UUID
    coins: int = Field(gt=0, le=1_000_000)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="LKR", pattern=r"^[A-Z]{3}$")
    usdValue: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class AccountName(BaseModel):
    name: str = Field(min_length=1, max_length=160, pattern=r"\S")


class Category(BaseModel):
    premier: bool


class FeatureAudience(BaseModel):
    audience: Literal["off", "premier", "all"]


@router.get("/staff/account-directory")
def account_directory(db: DB, principal: Staff):
    subject_count = select(func.count()).select_from(StudentSubject).where(
        StudentSubject.student_id == User.id).correlate(User).scalar_subquery()
    query = select(User, StudentProfile.course_id, subject_count).outerjoin(
        StudentProfile, StudentProfile.student_id == User.id)
    if principal.user.role == "operator":
        query = query.where(User.role.in_(("parent", "student")))
    return [
        {"ref": user.public_ref, "name": user.display_name, "username": user.username,
         "role": user.role, "active": user.is_active, "lastLoginAt": user.last_login_at,
         "course": course_enrolment.COURSES.get(course_id) if user.role == "student" else None,
         "subjectCount": count}
        for user, course_id, count in db.execute(query.order_by(User.display_name, User.username))
    ]


@router.get("/staff/learners")
def learners(db: DB, principal: Staff):
    return [{"ref": user.public_ref, "id": str(user.id), "name": user.display_name,
             "username": user.username, "role": user.role, "lastLoginAt": user.last_login_at,
             **({"wallet": student_coins.snapshot(db, user.id, staff=True),
                 **({"premier": student_rollout.is_premier(db, user.id)} if principal.user.role == "admin" else {})}
                if user.role == "student" else {})}
            for user in db.scalars(select(User).where(
                User.role.in_(("parent", "student")), User.is_active.is_(True)).order_by(User.display_name))]


@router.post("/staff/learners/{ref}/name")
def rename(ref: str, payload: AccountName, db: DB, principal: StaffWrite):
    target = db.scalar(select(User).where(User.public_ref == ref, User.is_active.is_(True),
                                        User.role.in_(("parent", "student"))).with_for_update())
    if not target:
        raise DomainError("account_not_found", "Choose an active Parent or Student.", 404)
    target.display_name = payload.name.strip()
    db.add(AuditEvent(actor_id=principal.user.id, action="account.renamed",
                      target_type="user", target_id=ref, event_data={}))
    db.commit()
    return {"name": target.display_name}


@router.post("/staff/learners/{ref}/ai-coins")
def allocate(ref: str, payload: Allocation, db: DB, principal: StaffWrite):
    return student_coins.allocate(db, principal.user, student_coins.student(db, ref), payload)


@router.get("/staff/ai-coins")
def allocations(db: DB, principal: Staff, student: str | None = None,
                offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=500)] = 50):
    actor = aliased(User)
    query = (select(StudentCoinEvent, User, actor.display_name).join(User, User.id == StudentCoinEvent.student_id)
             .outerjoin(actor, actor.id == StudentCoinEvent.actor_id).where(StudentCoinEvent.kind == "allocation"))
    if student:
        query = query.where(User.public_ref == student)
    return [{"student": user.display_name, "studentRef": user.public_ref, "actor": name,
             "coins": entry.coins, "assignedAt": entry.created_at,
             **({"amount": entry.detail["amount"], "currency": entry.detail["currency"]}
                if principal.user.role == "admin" or entry.actor_id == principal.user.id else {}),
             **({"usdValue": entry.detail.get("usdValue")} if principal.user.role == "admin" else {})}
            for entry, user, name in db.execute(query.order_by(StudentCoinEvent.created_at.desc(), StudentCoinEvent.id.desc()).offset(offset).limit(limit))]


@router.get("/student/ai-coins")
def wallet(db: DB, principal: Student):
    return {**student_coins.snapshot(db, principal.user.id),
            "features": {feature: student_rollout.allowed(db, principal.user.id, feature)
                         for feature in student_rollout.FEATURES}}


@router.post("/admin/learners/{ref}/premier")
def category(ref: str, payload: Category, db: DB, principal: AdminWrite):
    user = student_coins.student(db, ref)
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    row = db.get(StudentRollout, user.id)
    if row:
        row.premier = payload.premier
    else:
        db.add(StudentRollout(student_id=user.id, premier=payload.premier))
    db.add(AuditEvent(actor_id=principal.user.id, action="student.category_updated",
                      target_type="user", target_id=ref, event_data=payload.model_dump()))
    db.commit()
    return payload


@router.get("/admin/student-feature-audiences")
def audiences(db: DB, _: Admin):
    return {**dict.fromkeys(student_rollout.FEATURES, "all"),
            **{row.feature: row.audience for row in db.scalars(select(StudentFeatureAudience))}}


@router.post("/admin/student-feature-audiences/{feature}")
def set_audience(feature: str, payload: FeatureAudience, db: DB, principal: AdminWrite):
    if feature not in student_rollout.FEATURES:
        raise DomainError("feature_not_found", "Unknown Student feature.", 404)
    from sqlalchemy.dialects.postgresql import insert
    statement = insert(StudentFeatureAudience).values(feature=feature, audience=payload.audience)
    db.execute(statement.on_conflict_do_update(index_elements=["feature"], set_={"audience": payload.audience}))
    db.add(AuditEvent(actor_id=principal.user.id, action="student.feature_audience_updated",
                      target_type="feature", target_id=feature, event_data=payload.model_dump()))
    db.commit()
    return payload


@router.get("/admin/ai-coins/costs")
def costs(db: DB, _: Admin, student: str | None = None, feature: str | None = None,
          model: str | None = None, since: date | None = None, until: date | None = None):
    query = select(AIInvocation, User.public_ref, User.role).outerjoin(User, User.id == AIInvocation.actor_id)
    ledger = select(StudentCoinEvent).join(User, User.id == StudentCoinEvent.student_id)
    if student:
        query = query.where(User.public_ref == student)
        ledger = ledger.where(User.public_ref == student)
    if feature:
        query = query.where(AIInvocation.purpose == feature)
    if model:
        query = query.where(AIInvocation.model == model)
    if since:
        since = datetime.combine(since, time.min, timezone.utc)
        query = query.where(AIInvocation.created_at >= since)
        ledger = ledger.where(StudentCoinEvent.created_at >= since)
    if until:
        until = datetime.combine(until, time.min, timezone.utc)
        query = query.where(AIInvocation.created_at < until)
        ledger = ledger.where(StudentCoinEvent.created_at < until)
    entries = list(db.scalars(ledger))
    debits = {entry.operation: -entry.coins for entry in entries if entry.kind == "debit"}
    reconciled, uncharged, unknown = Decimal(0), Decimal(0), 0
    seen_operations = set()
    input_tokens = output_tokens = 0
    provider_calls = {"student": 0, "staffOrPlatform": 0}
    operations = set()
    for call, _, role in db.execute(query):
        provider_calls["student" if role == "student" else "staffOrPlatform"] += 1
        input_tokens += call.input_tokens or 0
        output_tokens += call.output_tokens or 0
        if ref := call.request_metadata.get("providerOperationId"):
            operations.add(UUID(ref))
        estimate = call.request_metadata.get("estimatedUsd")
        operation = call.request_metadata.get("operationRef")
        if estimate is None:
            unknown += 1
        elif role == "student" and debits.get(operation):
            reconciled += Decimal(estimate)
            seen_operations.add(operation)
        else:
            uncharged += Decimal(estimate)
    failed_attempts = sum(1 for _ in db.scalars(select(AIProviderAttempt.id).where(
        AIProviderAttempt.operation_id.in_(operations), AIProviderAttempt.status == "failed"))) if operations else 0
    attributed_coins = sum(debits[operation] for operation in seen_operations)
    return {"allocated": sum(e.coins for e in entries if e.kind == "allocation"),
            "spent": sum(debits.values()), "expiredUnused": -sum(e.coins for e in entries if e.kind == "expiry"),
            "studentInvocations": provider_calls["student"], "staffOrPlatformInvocations": provider_calls["staffOrPlatform"],
            "inputTokens": input_tokens, "outputTokens": output_tokens, "unknownEstimates": unknown, "failedRouterAttemptsWithUnknownCost": failed_attempts,
            "attributedCoins": attributed_coins, "attributedUsd": str(reconciled), "unchargedUsd": str(uncharged),
            "usdPer100Coins": str(reconciled * 100 / attributed_coins) if attributed_coins else None}
