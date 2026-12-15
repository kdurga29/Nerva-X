"""Transaction-safe AI credit accounting.

Credits are token-quota units, not money or payment entitlements. Provider
costs are recorded separately and are configurable by the operator.
"""
import math
import os
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, text

from codepulse.storage import AiSpendingLimit, AiUsage, CreditAccount, CreditLedger, session


class CreditLimitExceeded(RuntimeError):
    pass


# Keep the historical premium plan readable for existing accounts; Stage 5
# only exposes Free, Starter and Pro for new purchases.
PLAN_DEFAULTS = {'free': 5, 'starter': 300, 'pro': 1000, 'premium': 50000}


def _periods(now=None):
    today = (now or datetime.now(timezone.utc)).date()
    return today.isoformat(), today.strftime('%Y-%m')


def _next_reset(period, monthly=False):
    if monthly:
        year, month = map(int, period.split('-'))
        first = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1, tzinfo=timezone.utc)
        return first.date().isoformat()
    return (datetime.fromisoformat(period).date() + timedelta(days=1)).isoformat()


def _env_int(name, default):
    try:
        return max(0, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def default_plan():
    plan = os.getenv('CODEPULSE_DEFAULT_PLAN', 'free').strip().lower()
    return plan if plan in PLAN_DEFAULTS else 'free'


def plan_credits(plan):
    return _env_int('CODEPULSE_PLAN_' + plan.upper() + '_CREDITS', PLAN_DEFAULTS[plan])


def plan_daily_limit(plan):
    # Free is a daily allowance; paid plans are finite credit packs unless an
    # operator explicitly configures a lower daily cap.
    default = 5 if plan == 'free' else plan_credits(plan)
    return _env_int('CODEPULSE_PLAN_' + plan.upper() + '_DAILY_CREDITS', default)


def credit_quantum():
    return max(1, _env_int('CODEPULSE_CREDIT_TOKEN_QUANTUM', 1000))


def _rate(name):
    try:
        return max(0.0, float(os.getenv(name, '0')))
    except ValueError:
        return 0.0


def estimated_cost(provider, input_tokens, output_tokens):
    prefix = 'CODEPULSE_' + provider.upper() + '_'
    return (input_tokens / 1_000_000 * _rate(prefix + 'INPUT_USD_PER_MILLION') +
            output_tokens / 1_000_000 * _rate(prefix + 'OUTPUT_USD_PER_MILLION'))


def _ensure_periods(account, daily, monthly):
    if account.monthly_period != monthly:
        account.monthly_period = monthly
        account.monthly_used = 0
    if account.daily_period != daily:
        account.daily_period = daily
        account.daily_used = 0
        if account.plan == 'free':
            account.credits_remaining = max(account.credits_remaining, plan_credits('free'))


def _insert_if_missing(db, model, values, conflict_column):
    columns = ', '.join(values)
    placeholders = ', '.join(':' + key for key in values)
    db.execute(text(f'INSERT INTO {model.__tablename__} ({columns}) VALUES ({placeholders}) '
                    f'ON CONFLICT ({conflict_column}) DO NOTHING'), values)


@dataclass(frozen=True)
class Reservation:
    user_id: str
    operation_id: str
    attempt: int
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost: float
    credits: int


def reserve_attempt(user_id, provider, model, prompt, output_budget, operation_id=None, attempt=0):
    """Reserve quota before a provider request; unique keys prevent duplicate charges."""
    if not user_id:
        return None
    operation_id = operation_id or uuid.uuid4().hex
    input_tokens = max(1, math.ceil(len(prompt.encode('utf-8')) / 4))
    output_tokens = max(1, output_budget)
    cost = estimated_cost(provider, input_tokens, output_tokens)
    credits = max(1, math.ceil((input_tokens + output_tokens) / credit_quantum()))
    daily, monthly = _periods()
    with session() as db:
        # SQLite's immediate writer lock and PostgreSQL row locks serialize quota admission.
        if db.bind.dialect.name == 'sqlite':
            db.connection().exec_driver_sql('BEGIN IMMEDIATE')
        _insert_if_missing(db, CreditAccount, {
            'user_id': user_id, 'plan': default_plan(),
            'credits_remaining': plan_credits(default_plan()), 'daily_used': 0,
            'monthly_used': 0, 'daily_period': daily, 'monthly_period': monthly}, 'user_id')
        account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == user_id).with_for_update())
        _ensure_periods(account, daily, monthly)
        existing = db.scalar(select(AiUsage).where(AiUsage.user_id == user_id,
            AiUsage.operation_id == operation_id, AiUsage.attempt == attempt).with_for_update())
        if existing:
            if existing.status == 'pending':
                return Reservation(user_id, operation_id, attempt, existing.provider, existing.model,
                                   existing.input_tokens, existing.output_tokens, existing.estimated_cost,
                                   max(0, -db.scalar(select(CreditLedger.credits).where(
                                       CreditLedger.user_id == user_id, CreditLedger.operation_id == operation_id,
                                       CreditLedger.attempt == attempt))))
            return None
        if account.credits_remaining < credits or account.daily_used + credits > plan_daily_limit(account.plan):
            raise CreditLimitExceeded('AI credit limit reached. Review usage or wait for the next reset.')
        limit = max(0.0, float(os.getenv('CODEPULSE_GLOBAL_AI_SPEND_USD', '10')))
        _insert_if_missing(db, AiSpendingLimit, {'key': 'global', 'period': monthly, 'reserved_cost': 0.0}, 'key')
        global_limit = db.scalar(select(AiSpendingLimit).where(AiSpendingLimit.key == 'global').with_for_update())
        if global_limit.period != monthly:
            global_limit.period, global_limit.reserved_cost = monthly, 0.0
        if limit and global_limit.reserved_cost + cost > limit:
            raise CreditLimitExceeded('AI global spending limit reached. Try again after the monthly reset.')
        account.credits_remaining -= credits
        account.daily_used += credits
        account.monthly_used += credits
        global_limit.reserved_cost += cost
        db.add(AiUsage(user_id=user_id, operation_id=operation_id, attempt=attempt,
                       provider=provider, model=model, input_tokens=input_tokens,
                       output_tokens=output_tokens, estimated_cost=cost, credits=credits))
        db.add(CreditLedger(user_id=user_id, operation_id=operation_id, attempt=attempt,
                            credits=-credits, status='reserved'))
        db.commit()
    return Reservation(user_id, operation_id, attempt, provider, model, input_tokens,
                       output_tokens, cost, credits)


def settle_attempt(reservation, result=None, error=None):
    if reservation is None:
        return
    status = 'success' if error is None else ('rate_limited' if 'HTTP 429' in str(error) else 'failed')
    result = result or {}
    input_tokens = int(result.get('prompt_tokens') or reservation.input_tokens)
    output_tokens = int(result.get('generated_tokens') or result.get('completion_tokens') or 0)
    actual_cost = estimated_cost(reservation.provider, input_tokens, output_tokens)
    actual_credits = max(1, math.ceil((input_tokens + output_tokens) / credit_quantum())) if status == 'success' else 0
    with session() as db:
        usage = db.scalar(select(AiUsage).where(AiUsage.user_id == reservation.user_id,
            AiUsage.operation_id == reservation.operation_id, AiUsage.attempt == reservation.attempt).with_for_update())
        if not usage or usage.status != 'pending':
            return
        ledger = db.scalar(select(CreditLedger).where(CreditLedger.user_id == reservation.user_id,
            CreditLedger.operation_id == reservation.operation_id, CreditLedger.attempt == reservation.attempt).with_for_update())
        account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == reservation.user_id).with_for_update())
        global_limit = db.scalar(select(AiSpendingLimit).where(AiSpendingLimit.key == 'global').with_for_update())
        reserved = max(0, -ledger.credits)
        adjustment = actual_credits - reserved
        account.credits_remaining -= adjustment
        account.daily_used += adjustment
        account.monthly_used += adjustment
        global_limit.reserved_cost += actual_cost - usage.estimated_cost
        usage.input_tokens, usage.output_tokens = input_tokens, output_tokens
        usage.estimated_cost, usage.credits, usage.status = actual_cost, actual_credits, status
        usage.error = str(error)[:400] if error else None
        ledger.credits, ledger.status = -actual_credits, status
        db.commit()


def usage_snapshot(user_id):
    daily, monthly = _periods()
    with session() as db:
        if db.bind.dialect.name == 'sqlite':
            db.connection().exec_driver_sql('BEGIN IMMEDIATE')
        _insert_if_missing(db, CreditAccount, {'user_id': user_id, 'plan': default_plan(),
            'credits_remaining': plan_credits(default_plan()), 'daily_used': 0, 'monthly_used': 0,
            'daily_period': daily, 'monthly_period': monthly}, 'user_id')
        account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == user_id).with_for_update())
        _ensure_periods(account, daily, monthly)
        db.commit()
        return {'plan': account.plan, 'available_credits': account.credits_remaining,
                'daily_consumed_credits': account.daily_used, 'monthly_consumed_credits': account.monthly_used,
                'daily_limit': plan_daily_limit(account.plan), 'monthly_limit': plan_credits(account.plan),
                'daily_reset': _next_reset(daily), 'monthly_reset': _next_reset(monthly, monthly=True),
                'global_limit_usd': max(0.0, float(os.getenv('CODEPULSE_GLOBAL_AI_SPEND_USD', '10')))}
