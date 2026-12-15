"""Cashfree sandbox checkout and idempotent credit allocation.

Cashfree credentials never leave the backend. Production mode is deliberately
rejected so a future live-payment change cannot be enabled accidentally.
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

from sqlalchemy import select

from codepulse.storage import (PaymentOrder, PaymentWebhookEvent, SandboxCreditAccount,
                               SandboxCreditLedger, User, session)
from codepulse.usage import _insert_if_missing


API_VERSION = '2025-01-01'
PLANS = {
    'starter': {'amount_paise': 19900, 'credits': 300, 'label': 'Starter'},
    'pro': {'amount_paise': 49900, 'credits': 1000, 'label': 'Pro'},
}


class PaymentError(RuntimeError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _mode():
    return os.getenv('CASHFREE_MODE', 'sandbox').strip().lower()


def enabled():
    return (os.getenv('CASHFREE_ENABLED', '0').strip() == '1'
            and _mode() == 'sandbox'
            and bool(os.getenv('CASHFREE_CLIENT_ID', '').strip())
            and bool(os.getenv('CASHFREE_CLIENT_SECRET', '').strip()))


def plans():
    return {'enabled': enabled(), 'mode': 'sandbox', 'currency': 'INR',
            'plans': [{'id': key, **value} for key, value in PLANS.items()]}


def sandbox_allowed_email(email):
    allowed = {item.strip().casefold() for item in os.getenv(
        'CASHFREE_SANDBOX_ALLOWED_EMAILS', '').split(',') if item.strip()}
    return bool(email) and email.casefold() in allowed


def access(user_id):
    with session() as db:
        user = db.get(User, user_id)
    return {'enabled': enabled(), 'mode': 'sandbox', 'environment': 'sandbox',
            'allowed': bool(user and sandbox_allowed_email(user.email))}


def _credentials():
    if not enabled():
        raise PaymentError('Cashfree sandbox payments are disabled.', 503)
    return (os.getenv('CASHFREE_CLIENT_ID', '').strip(),
            os.getenv('CASHFREE_CLIENT_SECRET', '').strip())


def _base_url():
    return 'https://sandbox.cashfree.com/pg/' if _mode() == 'sandbox' else 'https://api.cashfree.com/pg/'


def _remote(method, path, payload=None):
    client_id, client_secret = _credentials()
    data = json.dumps(payload, separators=(',', ':')).encode() if payload is not None else None
    request = urllib.request.Request(_base_url() + path.lstrip('/'), data=data, method=method,
                                     headers={'x-client-id': client_id, 'x-client-secret': client_secret,
                                              'x-api-version': API_VERSION, 'Accept': 'application/json',
                                              'Content-Type': 'application/json',
                                              'User-Agent': 'NervaX/1 payment-client'})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError:
        raise PaymentError('Cashfree rejected the payment request. Retry later.', 502) from None
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
        raise PaymentError('Cashfree is temporarily unavailable. Retry later.', 502) from None


def _validate_key(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', value):
        raise PaymentError('A valid payment request key is required.', 422)
    return value


def _view(order):
    return {'id': order.id, 'provider': 'cashfree' if order.cashfree_order_id else 'legacy',
            'environment': order.payment_environment or 'legacy',
            'is_sandbox': order.payment_environment == 'sandbox',
            'plan': order.plan, 'amount_paise': order.amount_paise, 'currency': order.currency,
            'credits': order.credits, 'status': order.status,
            'cashfree_order_id': order.cashfree_order_id,
            'cashfree_payment_id': order.cashfree_payment_id,
            'created': order.created, 'updated': order.updated}


def _customer_phone(user_id):
    digits = ''.join(str(int(char, 16) % 10) for char in user_id[:9])
    return '9' + digits.ljust(9, '0')


def _return_url():
    return_url = os.getenv('CASHFREE_RETURN_URL', '').strip()
    if not return_url or '{order_id}' not in return_url:
        raise PaymentError('Cashfree return URL is not configured.', 503)
    local_url = return_url.startswith(('http://localhost:', 'http://127.0.0.1:'))
    if (not return_url.startswith('https://') and not local_url) or len(return_url) > 500:
        raise PaymentError('Cashfree return URL must use HTTPS.', 503)
    return return_url


def create_order(user_id, plan, idempotency_key):
    if plan not in PLANS:
        raise PaymentError('Only Starter and Pro plans can be purchased.', 422)
    idempotency_key = _validate_key(idempotency_key)
    _credentials()
    return_url = _return_url()
    with session() as db:
        user = db.get(User, user_id)
        if not user:
            raise PaymentError('User account was not found.', 404)
        if not sandbox_allowed_email(user.email):
            raise PaymentError('Cashfree Sandbox access is restricted to approved accounts.', 403)
        customer_email = user.email
        existing = db.scalar(select(PaymentOrder).where(PaymentOrder.user_id == user_id,
                                                         PaymentOrder.idempotency_key == idempotency_key))
        if existing:
            return {**_view(existing), 'payment_session_id': existing.cashfree_payment_session_id}
    pricing = PLANS[plan]
    order_id = f'nx_{user_id[:8]}_{idempotency_key[:12]}_{hashlib.sha256(idempotency_key.encode()).hexdigest()[:8]}'
    remote = _remote('POST', 'orders', {
        'order_id': order_id,
        'order_amount': pricing['amount_paise'] / 100,
        'order_currency': 'INR',
        'customer_details': {'customer_id': user_id, 'customer_email': customer_email,
                             'customer_phone': _customer_phone(user_id)},
        'order_meta': {'return_url': return_url},
        'order_note': f'Nerva X {plan} AI credits',
    })
    cashfree_order_id = remote.get('order_id')
    payment_session_id = remote.get('payment_session_id')
    if not isinstance(cashfree_order_id, str) or not isinstance(payment_session_id, str):
        raise PaymentError('Cashfree returned an invalid payment session.', 502)
    try:
        with session() as db:
            order = PaymentOrder(user_id=user_id, idempotency_key=idempotency_key,
                                 razorpay_order_id=f'legacy_{order_id}', plan=plan,
                                 amount_paise=pricing['amount_paise'], credits=pricing['credits'],
                                 cashfree_order_id=cashfree_order_id,
                                 cashfree_payment_session_id=payment_session_id,
                                 payment_environment='sandbox')
            db.add(order)
            db.commit()
            return {**_view(order), 'payment_session_id': payment_session_id}
    except Exception:
        with session() as db:
            existing = db.scalar(select(PaymentOrder).where(PaymentOrder.user_id == user_id,
                                                             PaymentOrder.idempotency_key == idempotency_key))
            if existing:
                return {**_view(existing), 'payment_session_id': existing.cashfree_payment_session_id}
        raise PaymentError('Payment order could not be recorded. Retry safely with the same request key.', 503) from None


def _cashfree_order(order_id):
    order = _remote('GET', f'orders/{order_id}')
    if order.get('order_id') != order_id:
        raise PaymentError('Cashfree order identity could not be verified.', 400)
    try:
        amount = round(float(order.get('order_amount')) * 100)
    except (TypeError, ValueError):
        raise PaymentError('Cashfree order amount could not be verified.', 400) from None
    if amount <= 0 or order.get('order_currency') != 'INR':
        raise PaymentError('Cashfree order currency or amount could not be verified.', 400)
    return order


def _allocate(order_id, payment_id):
    with session() as db:
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id).with_for_update())
        if not order:
            raise PaymentError('Payment order was not found.', 404)
        if order.payment_environment != 'sandbox':
            raise PaymentError('This payment is not eligible for sandbox credit allocation.', 409)
        if order.cashfree_payment_id and order.cashfree_payment_id != payment_id:
            raise PaymentError('Payment order is already associated with another payment.', 409)
        ledger = db.scalar(select(SandboxCreditLedger).where(SandboxCreditLedger.user_id == order.user_id,
                                                       SandboxCreditLedger.operation_id == f'payment:{order.id}',
                                                       SandboxCreditLedger.attempt == 0).with_for_update())
        if ledger and ledger.status == 'sandbox_payment_captured':
            order.status, order.cashfree_payment_id = 'captured', payment_id
            order.updated = time.time()
            db.commit()
            return order, False
        _insert_if_missing(db, SandboxCreditAccount, {'user_id': order.user_id,
            'credits_remaining': 0, 'total_credited': 0,
            'created': time.time(), 'updated': time.time()}, 'user_id')
        account = db.scalar(select(SandboxCreditAccount).where(
            SandboxCreditAccount.user_id == order.user_id).with_for_update())
        account.credits_remaining += order.credits
        account.total_credited += order.credits
        account.updated = time.time()
        if not ledger:
            ledger = SandboxCreditLedger(user_id=order.user_id, operation_id=f'payment:{order.id}', attempt=0,
                                        credits=order.credits, status='sandbox_payment_captured')
            db.add(ledger)
        else:
            ledger.credits, ledger.status = order.credits, 'sandbox_payment_captured'
        order.status, order.cashfree_payment_id, order.updated = 'captured', payment_id, time.time()
        db.commit()
        return order, True


def verify_payment(user_id, order_id):
    with session() as db:
        stored = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id,
                                                       PaymentOrder.user_id == user_id))
        if not stored:
            raise PaymentError('Payment order was not found.', 404)
        if stored.payment_environment != 'sandbox':
            raise PaymentError('This payment is not eligible for sandbox verification.', 409)
    remote = _cashfree_order(order_id)
    if round(remote['order_amount'] * 100) != stored.amount_paise:
        raise PaymentError('Payment amount does not match the selected plan.', 400)
    status = str(remote.get('order_status', '')).upper()
    if status == 'PAID':
        payment_id = str(remote.get('cf_payment_id') or f'order:{order_id}')
        order, allocated = _allocate(order_id, payment_id)
        return {'status': order.status, 'allocated': allocated, 'credits': order.credits,
                'is_sandbox': order.payment_environment == 'sandbox', 'currency': order.currency,
                'amount_paise': order.amount_paise}
    mapped = 'failed' if status in {'EXPIRED', 'FAILED', 'CANCELLED'} else 'pending'
    with session() as db:
        stored = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id,
                                                       PaymentOrder.user_id == user_id).with_for_update())
        stored.status, stored.updated = mapped, time.time()
        db.commit()
    return {'status': mapped, 'allocated': False, 'credits': 0,
            'is_sandbox': stored.payment_environment == 'sandbox', 'currency': stored.currency,
            'amount_paise': stored.amount_paise}


def cancel_order(user_id, order_id):
    with session() as db:
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id,
                                                     PaymentOrder.user_id == user_id).with_for_update())
        if not order:
            raise PaymentError('Payment order was not found.', 404)
        if order.status in {'created', 'pending'}:
            order.status, order.updated = 'cancelled', time.time()
            db.commit()
        return {'status': order.status, 'allocated': False, 'credits': 0}


def _webhook_signature(body, timestamp):
    secret = os.getenv('CASHFREE_CLIENT_SECRET', '').strip()
    digest = hmac.new(secret.encode(), (timestamp + body.decode('utf-8')).encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def _webhook_key(body, event_id):
    if not event_id:
        return hashlib.sha256(body).hexdigest()
    return event_id if len(event_id) <= 160 else hashlib.sha256(event_id.encode()).hexdigest()


def _begin_webhook(key, event):
    with session() as db:
        stored = db.get(PaymentWebhookEvent, key)
        if stored and stored.status == 'processed':
            return True
        if stored:
            # Ignored/failed events remain retryable when the provider later
            # redelivers them after payments are enabled.
            stored.status, stored.event = 'received', event
        else:
            db.add(PaymentWebhookEvent(event_id=key, event=event, status='received'))
        db.commit()
    return False


def _finish_webhook(key, status):
    with session() as db:
        stored = db.get(PaymentWebhookEvent, key)
        if not stored:
            raise PaymentError('Payment webhook event could not be recorded.', 503)
        stored.status = status
        db.commit()


def _dashboard_test_event(document, event):
    marker = document.get('test') is True or (document.get('data') or {}).get('test') is True
    return marker or event.upper() in {'TEST', 'WEBHOOK_TEST', 'WEBHOOK_TEST_EVENT'}


def handle_webhook(body, signature, timestamp, event_id=None):
    if not timestamp or not signature or not hmac.compare_digest(_webhook_signature(body, timestamp), signature):
        raise PaymentError('Cashfree webhook signature verification failed.', 401)
    try:
        document = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        raise PaymentError('Payment webhook payload is invalid.', 400) from None
    event = str(document.get('type') or document.get('event') or '')[:64]
    key = _webhook_key(body, event_id)
    if _begin_webhook(key, event):
        return {'status': 'duplicate'}
    if not enabled():
        _finish_webhook(key, 'ignored')
        return {'status': 'ignored', 'reason': 'payments_disabled'}
    data = document.get('data') or {}
    payment = data.get('payment') or {}
    order_data = data.get('order') or {}
    order_id = order_data.get('order_id') or payment.get('order_id')
    payment_id = payment.get('cf_payment_id') or payment.get('payment_id') or f'event:{key}'
    status = str(order_data.get('order_status') or payment.get('payment_status') or '').upper()
    if _dashboard_test_event(document, event):
        _finish_webhook(key, 'ignored')
        return {'status': 'ignored', 'reason': 'dashboard_test'}
    if not order_id:
        raise PaymentError('Payment webhook order details are incomplete.', 400)
    try:
        remote = _cashfree_order(order_id)
        with session() as db:
            local = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id).with_for_update())
            if not local:
                raise PaymentError('Payment order was not found.', 404)
            if local.payment_environment != 'sandbox':
                raise PaymentError('This payment is not eligible for sandbox processing.', 409)
            if round(remote['order_amount'] * 100) != local.amount_paise or remote.get('order_currency') != 'INR':
                raise PaymentError('Payment amount or currency does not match the order.', 400)
        if str(remote.get('order_status', '')).upper() == 'PAID' and status in {'', 'PAID', 'SUCCESS'}:
            stored_order, _ = _allocate(order_id, str(payment_id))
            result = {'status': stored_order.status}
        else:
            mapped = 'failed' if status in {'FAILED', 'CANCELLED', 'EXPIRED', 'USER_DROPPED'} else 'pending'
            with session() as db:
                local = db.scalar(select(PaymentOrder).where(PaymentOrder.cashfree_order_id == order_id).with_for_update())
                local.status, local.updated = mapped, time.time()
                db.commit()
            result = {'status': mapped}
        _finish_webhook(key, 'processed')
        return result
    except Exception:
        _finish_webhook(key, 'failed')
        raise


def history(user_id):
    with session() as db:
        orders = db.scalars(select(PaymentOrder).where(PaymentOrder.user_id == user_id)
                            .order_by(PaymentOrder.created.desc()).limit(50))
        return [_view(order) for order in orders]


def sandbox_balance(user_id):
    with session() as db:
        account = db.get(SandboxCreditAccount, user_id)
        return {'environment': 'sandbox', 'is_sandbox': True,
                'available_credits': account.credits_remaining if account else 0,
                'total_credited': account.total_credited if account else 0}
