"""Per-student wallet and immutable usage ledger."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import ceil
from uuid import uuid4

from sqlalchemy import exists, func, select
from sqlalchemy.orm import aliased

from app.errors import DomainError
from app.models import AIInvocation, StudentCoinEvent, StudentCoinWallet, StudentProfile, User

RATE_VERSION = 'local-v2'
UNITS_PER_COIN = {'text': 10, 'voice': 60}


def student(db, reference):
    user = db.scalar(select(User).where(User.public_ref == reference, User.role == 'student',
                                        User.is_active.is_(True)))
    if not user:
        raise DomainError('student_not_found', 'Choose an active student.', 404)
    return user


def _event(db, student_id, operation, kind):
    return db.scalar(select(StudentCoinEvent).where(
        StudentCoinEvent.student_id == student_id, StudentCoinEvent.operation == operation,
        StudentCoinEvent.kind == kind))


def _record(db, student_id, operation, kind, coins, detail, actor_id=None):
    event = StudentCoinEvent(student_id=student_id, actor_id=actor_id, operation=operation,
                            kind=kind, coins=coins, detail=detail)
    db.add(event)
    return event


def _lock(db, student_id):
    db.execute(select(StudentProfile.student_id).where(StudentProfile.student_id == student_id).with_for_update())
    return db.get(StudentCoinWallet, student_id, populate_existing=True)


def _expire(db, wallet, now):
    if wallet and wallet.expires_at <= now and wallet.balance:
        _record(db, wallet.student_id, f'expiry:{uuid4().hex}', 'expiry', -wallet.balance, {'expiredAt': wallet.expires_at.isoformat()})
        wallet.balance = 0


def _pending(db, student_id):
    reservation = aliased(StudentCoinEvent)
    terminal = exists(select(StudentCoinEvent.id).where(
        StudentCoinEvent.student_id == reservation.student_id,
        StudentCoinEvent.operation == reservation.operation,
        StudentCoinEvent.kind.in_(("debit", "release"))))
    return db.scalars(select(reservation).where(
        reservation.student_id == student_id, reservation.kind == "reserve", ~terminal))


def _last_wallet_expiry(db, student_id):
    last_expiry = db.scalar(select(StudentCoinEvent).where(
        StudentCoinEvent.student_id == student_id, StudentCoinEvent.kind == "expiry"
    ).order_by(StudentCoinEvent.created_at.desc()).limit(1))
    effective_date = last_expiry.detail.get("expiredAt") if last_expiry else None
    return datetime.fromisoformat(effective_date) if effective_date else None


def _from_expired_wallet(reservation, expired_at):
    initial_expiry = reservation.detail.get("initialExpiry")
    return bool(initial_expiry and expired_at and datetime.fromisoformat(initial_expiry) <= expired_at)


def _reserved(db, student_id, now):
    expired_at = _last_wallet_expiry(db, student_id)
    total = 0
    for reservation in list(_pending(db, student_id)):
        # Voice sessions can run for an hour. Leave time for provider and browser cleanup.
        deadline = reservation.created_at + timedelta(hours=2)
        if deadline <= now or _from_expired_wallet(reservation, expired_at):
            _record(db, student_id, reservation.operation, "release", 0, {"reason": "reservation_expired"})
        else:
            total += reservation.coins
    return total


def snapshot(db, student_id, *, staff=False):
    wallet = db.get(StudentCoinWallet, student_id)
    expired = bool(wallet and wallet.expires_at <= datetime.now(timezone.utc))
    balance = wallet.balance if wallet and not expired else 0
    baseline = wallet.baseline if wallet else 0
    tokens = db.scalar(select(func.coalesce(func.sum(AIInvocation.total_tokens), 0)).where(
        AIInvocation.actor_id == student_id))
    last_invocation = db.scalar(select(func.max(AIInvocation.completed_at)).where(
        AIInvocation.actor_id == student_id, AIInvocation.status == "completed"))
    last_debit = db.scalar(select(func.max(StudentCoinEvent.created_at)).where(
        StudentCoinEvent.student_id == student_id, StudentCoinEvent.kind == "debit"))
    last_activity = max((value for value in (last_invocation, last_debit) if value is not None), default=None)
    result = dict(balance=balance, baseline=baseline, percent=(balance * 100 / baseline if baseline else 0),
                  expiresAt=wallet.expires_at if wallet else None, expired=expired, textTokens=tokens, lastAiUsedAt=last_activity)
    if staff:
        usage = {}
        for entry in db.scalars(select(StudentCoinEvent).where(
                StudentCoinEvent.student_id == student_id, StudentCoinEvent.kind == "debit")):
            feature = entry.detail.get("feature") or entry.detail["dimension"]
            summary = usage.setdefault(feature, {"coins": 0, "units": 0})
            summary["coins"] -= entry.coins
            summary["units"] += entry.detail["units"]
        result["usageByFeature"] = usage
    return result


def allocate(db, actor, user, payload):
    wallet = _lock(db, user.id)
    operation = f'allocation:{payload.requestId}'
    detail = {'amount': str(payload.amount), 'currency': payload.currency, 'usdValue': str(payload.usdValue)}
    existing = _event(db, user.id, operation, 'allocation')
    if existing:
        if (existing.coins, existing.actor_id, existing.detail) != (payload.coins, actor.id, detail):
            raise DomainError('coin_assignment_conflict', 'This assignment identifier was used for a different top-up.', 409)
        return snapshot(db, user.id)
    now = datetime.now(timezone.utc)
    _expire(db, wallet, now)
    try:
        expiry = now.replace(year=now.year + 1)
    except ValueError:
        expiry = now.replace(year=now.year + 1, day=28)
    if not wallet:
        wallet = StudentCoinWallet(student_id=user.id, balance=0, baseline=0, expires_at=expiry)
        db.add(wallet)
    if wallet.balance + payload.coins > 1_000_000_000:
        raise DomainError('coin_balance_limit', 'This top-up exceeds the supported balance.', 422)
    wallet.balance += payload.coins
    wallet.baseline = wallet.balance
    wallet.expires_at = expiry
    _record(db, user.id, operation, 'allocation', payload.coins, detail, actor.id)
    db.commit()
    return snapshot(db, user.id)


def reserve(db, student_id, operation, dimension, units, *, feature=None):
    wallet = _lock(db, student_id)
    now = datetime.now(timezone.utc)
    _expire(db, wallet, now)
    if _event(db, student_id, operation, 'reserve'):
        return
    rate = UNITS_PER_COIN[dimension]
    amount = max(1, ceil(units / rate))
    if not wallet or wallet.balance - _reserved(db, student_id, now) < amount:
        raise DomainError('student_coins_insufficient', 'There are not enough available AI Coins for this request.', 429)
    _record(db, student_id, operation, 'reserve', amount,
            {'dimension': dimension, 'unitsPerCoin': rate, 'rateVersion': RATE_VERSION,
             'initialExpiry': wallet.expires_at.isoformat(), 'feature': feature})
    db.flush()


def finish(db, student_id, operation, units=None):
    wallet = _lock(db, student_id)
    reservation = _event(db, student_id, operation, 'reserve')
    if not reservation or any(_event(db, student_id, operation, kind) for kind in ('debit', 'release')):
        return
    _expire(db, wallet, datetime.now(timezone.utc))
    if units is None or _from_expired_wallet(reservation, _last_wallet_expiry(db, student_id)):
        _record(db, student_id, operation, 'release', 0, {})
    else:
        wanted = ceil(units / reservation.detail['unitsPerCoin'])
        charged = min(wanted, reservation.coins, wallet.balance)
        wallet.balance -= charged
        _record(db, student_id, operation, 'debit', -charged,
                {**reservation.detail, 'units': units, 'uncollectedCoins': wanted - charged})
    db.flush()


def estimate(settings, model, input_tokens, output_tokens):
    rates = settings.ai_usd_rates.get(model)
    if not rates or input_tokens is None or output_tokens is None:
        return None
    return str((Decimal(str(rates[0])) * input_tokens +
                Decimal(str(rates[1])) * output_tokens) / 1_000_000)
