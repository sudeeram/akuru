from collections import defaultdict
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
from app.services import course_enrolment, guided_rewards, student_coins, student_rollout

router = APIRouter(tags=["student commerce"])
DB = Annotated[Session, Depends(get_db)]
Staff = Annotated[Principal, Depends(require_roles("admin", "operator"))]
StaffWrite = Annotated[Principal, Depends(require_csrf_roles("admin", "operator"))]
Admin = Annotated[Principal, Depends(require_roles("admin"))]
AdminWrite = Annotated[Principal, Depends(require_csrf_roles("admin"))]
Student = Annotated[Principal, Depends(require_roles("student"))]

# These keys store navigation preferences only. Tutor access uses FEATURES.
NAVIGATION_LINKS = ("progress", "plan", "subjects", "textbooks", "flashcards", "exams", "community")
NAVIGATION_PREFIX = "navigation:"


def _navigation(db: Session, category: str = "student") -> dict[str, bool]:
    prefix = "navigation:premier:" if category == "premier" else NAVIGATION_PREFIX
    hidden = set(db.scalars(select(StudentFeatureAudience.feature).where(
        StudentFeatureAudience.feature.in_([prefix + link for link in NAVIGATION_LINKS]),
        StudentFeatureAudience.audience == "premier",
    )))
    return {link: prefix + link not in hidden for link in NAVIGATION_LINKS}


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


class NavigationVisibility(BaseModel):
    visible: bool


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
    navigation = _navigation(db, "premier" if student_rollout.is_premier(db, principal.user.id) else "student")
    return {**student_coins.snapshot(db, principal.user.id),
            "navigation": navigation,
            "xp": guided_rewards.totals(db, [principal.user.id]).get(principal.user.id, 0),
            "features": {feature: student_rollout.allowed(db, principal.user.id, feature)
                         for feature in student_rollout.FEATURES}}


@router.post("/admin/learners/{ref}/premier")
def category(ref: str, payload: Category, db: DB, principal: AdminWrite):
    user = student_coins.student(db, ref)
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    db.get(StudentProfile, user.id, with_for_update=True)
    row = db.get(StudentRollout, user.id)
    if row:
        row.premier = payload.premier
        if not payload.premier:
            row.practice_feedback = False
    else:
        db.add(StudentRollout(student_id=user.id, premier=payload.premier))
    db.add(AuditEvent(actor_id=principal.user.id, action="student.category_updated",
                      target_type="user", target_id=ref, event_data=payload.model_dump()))
    db.commit()
    return payload


@router.get("/admin/student-feature-audiences")
def audiences(db: DB, _: Admin):
    return {**dict.fromkeys(student_rollout.FEATURES, "all"),
            **{row.feature: row.audience for row in db.scalars(select(StudentFeatureAudience).where(
                StudentFeatureAudience.feature.in_(student_rollout.FEATURES)))}}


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


@router.get("/admin/student-navigation")
def get_navigation(db: DB, _: Admin, category: Literal["student", "premier"] = "student") -> dict[str, bool]:
    return _navigation(db, category)


@router.post("/admin/student-navigation/{link}", response_model=NavigationVisibility)
def set_navigation(link: str, payload: NavigationVisibility, db: DB, principal: AdminWrite,
                   category: Literal["student", "premier"] = "student"):
    if link not in NAVIGATION_LINKS:
        raise DomainError("navigation_link_not_configurable", "This navigation link cannot be configured.", 404)
    from sqlalchemy.dialects.postgresql import insert

    audience = "all" if payload.visible else "premier"
    statement = insert(StudentFeatureAudience).values(feature=("navigation:premier:" if category == "premier" else NAVIGATION_PREFIX) + link, audience=audience)
    db.execute(statement.on_conflict_do_update(index_elements=["feature"], set_={"audience": audience}))
    db.add(AuditEvent(actor_id=principal.user.id, action="student.navigation_updated",
                      target_type="feature", target_id=link, event_data={**payload.model_dump(), "category": category}))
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
    debits = {(entry.student_id, entry.operation): -entry.coins for entry in entries if entry.kind == "debit"}
    debit_entries = {(entry.student_id, entry.operation): entry for entry in entries if entry.kind == "debit"}
    reconciled, uncharged, unknown = Decimal(0), Decimal(0), 0
    estimates_by_operation = defaultdict(Decimal)
    unpriced_operations = set()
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
        operation = (call.actor_id, call.request_metadata.get("operationRef"))
        if estimate is None:
            unknown += 1
            unpriced_operations.add(operation)
        elif role == "student" and debits.get(operation):
            estimates_by_operation[operation] += Decimal(estimate)
        else:
            uncharged += Decimal(estimate)
    failed_attempts = sum(1 for _ in db.scalars(select(AIProviderAttempt.id).where(
        AIProviderAttempt.operation_id.in_(operations), AIProviderAttempt.status == "failed"))) if operations else 0
    partially_priced = Decimal(0)
    usd_by_student = defaultdict(Decimal)
    coins_by_student = defaultdict(int)
    projected_text_coins = defaultdict(int)
    projected_text_usd = defaultdict(Decimal)
    text_rate = student_coins.UNITS_PER_COIN["text"]
    for operation, usd in estimates_by_operation.items():
        if operation in unpriced_operations:
            partially_priced += usd
            continue
        learner_id, _ = operation
        usd_by_student[learner_id] += usd
        coins_by_student[learner_id] += debits[operation]
        detail = debit_entries[operation].detail
        units = detail.get("units")
        if detail.get("dimension") == "text" and type(units) is int and units > 0:
            projected_text_coins[learner_id] += (units + text_rate - 1) // text_rate
            projected_text_usd[learner_id] += usd
    def projected_rate(coins, usd):
        return str(usd * 10_000 / coins) if coins else None
    reconciled = sum(usd_by_student.values(), Decimal(0))
    attributed_coins = sum(coins_by_student.values())
    learners = select(User).where(User.role == "student").order_by(User.display_name, User.public_ref)
    if student:
        learners = learners.where(User.public_ref == student)
    per_student = [
        {"studentRef": learner.public_ref, "name": learner.display_name,
         "attributedCoins": coins_by_student[learner.id], "attributedUsd": str(usd_by_student[learner.id]),
         "projectedTextUsdPer10000Coins": projected_rate(projected_text_coins[learner.id], projected_text_usd[learner.id]),
         "usdPer100Coins": str(usd_by_student[learner.id] * 100 / coins_by_student[learner.id])
                           if coins_by_student[learner.id] else None}
        for learner in db.scalars(learners)
    ]
    return {"allocated": sum(e.coins for e in entries if e.kind == "allocation"),
            "spent": sum(debits.values()), "expiredUnused": -sum(e.coins for e in entries if e.kind == "expiry"),
            "studentInvocations": provider_calls["student"], "staffOrPlatformInvocations": provider_calls["staffOrPlatform"],
            "inputTokens": input_tokens, "outputTokens": output_tokens, "unknownEstimates": unknown, "failedRouterAttemptsWithUnknownCost": failed_attempts,
            "attributedCoins": attributed_coins, "attributedUsd": str(reconciled), "unchargedUsd": str(uncharged),
            "partiallyPricedUsd": str(partially_priced),
            "usdPer100Coins": str(reconciled * 100 / attributed_coins) if attributed_coins else None,
            "textTokensPerCoin": text_rate,
            "projectedTextUsdPer10000Coins": projected_rate(sum(projected_text_coins.values()), sum(projected_text_usd.values(), Decimal(0))),
            "perStudent": per_student}
