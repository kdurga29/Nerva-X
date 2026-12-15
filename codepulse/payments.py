"""Razorpay test-mode orders and idempotent credit allocation.

Payment secrets never leave the backend. Live mode is intentionally rejected;
the operator must explicitly enable Razorpay test credentials.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import select

from codepulse.storage import CreditAccount, CreditLedger, PaymentOrder, PaymentWebhookEvent, session
from codepulse.usage import _insert_if_missing, _periods, default_plan, plan_credits


PLANS = {
    'starter': {'amount_paise': 19900, 'credits': 300, 'label': 'Starter'},
    'pro': {'amount_paise': 49900, 'credits': 1000, 'label': 'Pro'},
}


class PaymentError(RuntimeError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def enabled():
    return (os.getenv('CODEPULSE_RAZORPAY_ENABLED', '0').strip() == '1'
            and os.getenv('CODEPULSE_RAZORPAY_MODE', 'test').strip().lower() == 'test'
            and os.getenv('RAZORPAY_KEY_ID', '').strip().startswith('rzp_test_')
            and bool(os.getenv('RAZORPAY_KEY_SECRET', '').strip())
            and bool(os.getenv('RAZORPAY_WEBHOOK_SECRET', '').strip()))


def plans():
    return {'enabled': enabled(), 'mode': 'test', 'currency': 'INR',
            'plans': [{'id': key, **value} for key, value in PLANS.items()]}


def _credentials():
    if not enabled():
        raise PaymentError('Razorpay test payments are disabled.', 503)
    return os.getenv('RAZORPAY_KEY_ID', '').strip(), os.getenv('RAZORPAY_KEY_SECRET', '').strip()


def _remote(method, path, payload=None):
    key_id, key_secret = _credentials()
    data = json.dumps(payload).encode() if payload is not None else None
    auth = base64.b64encode(f'{key_id}:{key_secret}'.encode()).decode()
    request = urllib.request.Request('https://api.razorpay.com/v1/' + path.lstrip('/'), data=data,
                                     method=method, headers={'Authorization': f'Basic {auth}',
                                                             'Content-Type': 'application/json',
                                                             'User-Agent': 'NervaX/1 payment-client'})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        raise PaymentError('Razorpay rejected the payment request. Retry later.', 502) from None
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
        raise PaymentError('Razorpay is temporarily unavailable. Retry later.', 502) from None


def _validate_key(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', value):
        raise PaymentError('A valid payment request key is required.', 422)
    return value


def _view(order):
    return {'id': order.id, 'plan': order.plan, 'amount_paise': order.amount_paise,
            'currency': order.currency, 'credits': order.credits, 'status': order.status,
            'razorpay_order_id': order.razorpay_order_id, 'razorpay_payment_id': order.razorpay_payment_id,
            'created': order.created, 'updated': order.updated}


def create_order(user_id, plan, idempotency_key):
    if plan not in PLANS:
        raise PaymentError('Only Starter and Pro plans can be purchased.', 422)
    idempotency_key = _validate_key(idempotency_key)
    _credentials()
    with session() as db:
        existing = db.scalar(select(PaymentOrder).where(PaymentOrder.user_id == user_id,
                                                         PaymentOrder.idempotency_key == idempotency_key))
        if existing:
            return {**_view(existing), 'key_id': os.getenv('RAZORPAY_KEY_ID').strip()}
    pricing = PLANS[plan]
    receipt = f'nx_{user_id[:16]}_{idempotency_key[:16]}'
    remote = _remote('POST', 'orders', {'amount': pricing['amount_paise'], 'currency': 'INR',
                                        'receipt': receipt, 'notes': {'plan': plan, 'credits': pricing['credits']}})
    order_id = remote.get('id')
    if not isinstance(order_id, str) or not order_id.startswith('order_'):
        raise PaymentError('Razorpay returned an invalid order.', 502)
    try:
        with session() as db:
            order = PaymentOrder(user_id=user_id, idempotency_key=idempotency_key,
                                 razorpay_order_id=order_id, plan=plan,
                                 amount_paise=pricing['amount_paise'], credits=pricing['credits'])
            db.add(order)
            db.commit()
            return {**_view(order), 'key_id': os.getenv('RAZORPAY_KEY_ID').strip()}
    except Exception:
        with session() as db:
            existing = db.scalar(select(PaymentOrder).where(PaymentOrder.user_id == user_id,
                                                             PaymentOrder.idempotency_key == idempotency_key))
            if existing:
                return {**_view(existing), 'key_id': os.getenv('RAZORPAY_KEY_ID').strip()}
        raise PaymentError('Payment order could not be recorded. Retry safely with the same request key.', 503) from None


def _allocate(order_id, payment_id):
    with session() as db:
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.razorpay_order_id == order_id).with_for_update())
        if not order:
            raise PaymentError('Payment order was not found.', 404)
        if order.razorpay_payment_id and order.razorpay_payment_id != payment_id:
            raise PaymentError('Payment order is already associated with another payment.', 409)
        ledger = db.scalar(select(CreditLedger).where(CreditLedger.user_id == order.user_id,
                                                       CreditLedger.operation_id == f'payment:{order.id}',
                                                       CreditLedger.attempt == 0).with_for_update())
        if ledger and ledger.status == 'payment_captured':
            order.status = 'captured'
            order.razorpay_payment_id = payment_id
            order.updated = time.time()
            db.commit()
            return order, False
        daily, monthly = _periods()
        _insert_if_missing(db, CreditAccount, {'user_id': order.user_id, 'plan': default_plan(),
            'credits_remaining': plan_credits(default_plan()), 'daily_used': 0, 'monthly_used': 0,
            'daily_period': daily, 'monthly_period': monthly}, 'user_id')
        account = db.scalar(select(CreditAccount).where(CreditAccount.user_id == order.user_id).with_for_update())
        if account.monthly_period != monthly:
            account.monthly_period, account.monthly_used = monthly, 0
        if account.daily_period != daily:
            account.daily_period, account.daily_used = daily, 0
        account.plan = order.plan
        account.credits_remaining += order.credits
        if not ledger:
            ledger = CreditLedger(user_id=order.user_id, operation_id=f'payment:{order.id}', attempt=0,
                                  credits=order.credits, status='payment_captured')
            db.add(ledger)
        else:
            ledger.credits, ledger.status = order.credits, 'payment_captured'
        order.status, order.razorpay_payment_id, order.updated = 'captured', payment_id, time.time()
        db.commit()
        return order, True


def verify_signature(order_id, payment_id, signature):
    secret = os.getenv('RAZORPAY_KEY_SECRET', '').strip()
    expected = hmac.new(secret.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(expected, signature)


def verify_payment(user_id, order_id, payment_id, signature):
    if not verify_signature(order_id, payment_id, signature):
        raise PaymentError('Payment signature verification failed.', 400)
    with session() as db:
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.razorpay_order_id == order_id,
                                                     PaymentOrder.user_id == user_id))
        if not order:
            raise PaymentError('Payment order was not found.', 404)
    payment = _remote('GET', f'payments/{payment_id}')
    if payment.get('order_id') != order_id:
        raise PaymentError('Payment does not belong to this order.', 400)
    status = payment.get('status')
    if status == 'captured':
        order, allocated = _allocate(order_id, payment_id)
        return {'status': order.status, 'allocated': allocated, 'credits': order.credits}
    if status in {'failed', 'cancelled'}:
        with session() as db:
            stored = db.scalar(select(PaymentOrder).where(PaymentOrder.razorpay_order_id == order_id,
                                                           PaymentOrder.user_id == user_id).with_for_update())
            stored.status = status
            stored.updated = time.time()
            db.commit()
        return {'status': status, 'allocated': False, 'credits': 0}
    with session() as db:
        stored = db.scalar(select(PaymentOrder).where(PaymentOrder.razorpay_order_id == order_id,
                                                       PaymentOrder.user_id == user_id).with_for_update())
        stored.status = 'pending'
        stored.updated = time.time()
        db.commit()
    return {'status': 'pending', 'allocated': False, 'credits': 0}


def cancel_order(user_id, order_id):
    with session() as db:
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.razorpay_order_id == order_id,
                                                     PaymentOrder.user_id == user_id).with_for_update())
        if not order:
            raise PaymentError('Payment order was not found.', 404)
        if order.status in {'created', 'pending'}:
            order.status, order.updated = 'cancelled', time.time()
            db.commit()
        return {'status': order.status, 'allocated': False, 'credits': 0}


def handle_webhook(body, signature, event_id):
    secret = os.getenv('RAZORPAY_WEBHOOK_SECRET', '').strip()
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        raise PaymentError('Payment webhook signature verification failed.', 401)
    if not event_id or len(event_id) > 160:
        raise PaymentError('Payment webhook event ID is required.', 400)
    try:
        document = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        raise PaymentError('Payment webhook payload is invalid.', 400) from None
    event = str(document.get('event', ''))
    with session() as db:
        stored = db.get(PaymentWebhookEvent, event_id)
        if stored and stored.status == 'processed':
            return {'status': 'duplicate'}
        if not stored:
            db.add(PaymentWebhookEvent(event_id=event_id, event=event, status='received'))
        db.commit()
    if event not in {'payment.captured', 'order.paid'}:
        with session() as db:
            stored = db.get(PaymentWebhookEvent, event_id)
            stored.status = 'ignored'
            db.commit()
        return {'status': 'ignored'}
    payment = document.get('payload', {}).get('payment', {}).get('entity', {})
    order = document.get('payload', {}).get('order', {}).get('entity', {})
    payment_id = payment.get('id')
    order_id = payment.get('order_id') or order.get('id')
    if payment.get('status') not in {None, 'captured'} or not payment_id or not order_id:
        raise PaymentError('Captured payment details are incomplete.', 400)
    try:
        stored_order, _ = _allocate(order_id, payment_id)
        with session() as db:
            stored = db.get(PaymentWebhookEvent, event_id)
            stored.status = 'processed'
            db.commit()
        return {'status': stored_order.status}
    except Exception:
        with session() as db:
            stored = db.get(PaymentWebhookEvent, event_id)
            if stored:
                stored.status = 'failed'
                db.commit()
        raise


def history(user_id):
    with session() as db:
        orders = db.scalars(select(PaymentOrder).where(PaymentOrder.user_id == user_id)
                            .order_by(PaymentOrder.created.desc()).limit(50))
        return [_view(order) for order in orders]
