import base64
import hashlib
import hmac
import json

import pytest

from codepulse import payments, storage


@pytest.fixture
def payment_db(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', f'sqlite:///{tmp_path / "payments.db"}')
    monkeypatch.setenv('CASHFREE_ENABLED', '1')
    monkeypatch.setenv('CASHFREE_MODE', 'sandbox')
    monkeypatch.setenv('CASHFREE_RETURN_URL', 'https://nerva-x.onrender.com/pricing?cashfree_order_id={order_id}')
    monkeypatch.setenv('CASHFREE_CLIENT_ID', 'sandbox-client')
    monkeypatch.setenv('CASHFREE_CLIENT_SECRET', 'sandbox-secret')
    storage.database.cache_clear()
    storage.migrate()
    with storage.session() as db:
        user = storage.User(email='payments@example.test', password='x')
        db.add(user)
        db.commit()
        user_id = user.id
    yield user_id
    storage.database.cache_clear()


def add_order(user_id, plan='starter'):
    pricing = payments.PLANS[plan]
    with storage.session() as db:
        order = storage.PaymentOrder(user_id=user_id, idempotency_key='request-key-1',
                                     razorpay_order_id='legacy_order_example', plan=plan,
                                     amount_paise=pricing['amount_paise'], credits=pricing['credits'],
                                     cashfree_order_id='cf_order_example',
                                     cashfree_payment_session_id='session_example')
        db.add(order)
        db.commit()


def test_payment_allocation_is_transactional_and_idempotent(payment_db):
    add_order(payment_db)
    first, allocated = payments._allocate('cf_order_example', 'cf_payment_example')
    second, duplicate = payments._allocate('cf_order_example', 'cf_payment_example')
    assert allocated is True
    assert duplicate is False
    assert first.status == second.status == 'captured'
    with storage.session() as db:
        account = db.get(storage.CreditAccount, payment_db)
        ledger = db.query(storage.CreditLedger).one()
        assert account.plan == 'starter'
        assert account.credits_remaining == 305
        assert ledger.credits == 300 and ledger.status == 'payment_captured'


def test_webhook_signature_and_duplicate_delivery(payment_db, monkeypatch):
    add_order(payment_db)
    monkeypatch.setattr(payments, '_remote', lambda method, path, payload=None: {
        'order_id': 'cf_order_example', 'order_amount': 199, 'order_currency': 'INR', 'order_status': 'PAID'})
    body = json.dumps({'type': 'PAYMENT_SUCCESS_WEBHOOK', 'data': {'order': {'order_id': 'cf_order_example', 'order_status': 'PAID'},
        'payment': {'cf_payment_id': 'cf_payment_webhook', 'payment_status': 'SUCCESS'}}}).encode()
    timestamp = '1700000000000'
    signature = base64.b64encode(hmac.new(b'sandbox-secret', (timestamp + body.decode()).encode(), hashlib.sha256).digest()).decode()
    assert payments.handle_webhook(body, signature, timestamp, 'delivery-1')['status'] == 'captured'
    assert payments.handle_webhook(body, signature, timestamp, 'delivery-1')['status'] == 'duplicate'
    with storage.session() as db:
        assert db.query(storage.CreditLedger).count() == 1


def test_invalid_webhook_does_not_allocate(payment_db):
    add_order(payment_db)
    with pytest.raises(payments.PaymentError, match='signature'):
        payments.handle_webhook(b'{}', 'invalid', '1700000000000', 'delivery-invalid')
    with storage.session() as db:
        assert db.query(storage.CreditLedger).count() == 0


def signed(body, timestamp='1700000000000'):
    signature = base64.b64encode(hmac.new(b'sandbox-secret', (timestamp + body.decode()).encode(), hashlib.sha256).digest()).decode()
    return signature, timestamp


def test_disabled_signed_webhook_is_ignored_then_retryable(payment_db, monkeypatch):
    add_order(payment_db)
    body = json.dumps({'type': 'PAYMENT_SUCCESS_WEBHOOK', 'data': {'order': {'order_id': 'cf_order_example', 'order_status': 'PAID'},
        'payment': {'cf_payment_id': 'cf_payment_disabled', 'payment_status': 'SUCCESS'}}}).encode()
    signature, timestamp = signed(body)
    monkeypatch.setenv('CASHFREE_ENABLED', '0')
    assert payments.handle_webhook(body, signature, timestamp, 'disabled-delivery') == {
        'status': 'ignored', 'reason': 'payments_disabled'}
    with storage.session() as db:
        assert db.get(storage.PaymentWebhookEvent, 'disabled-delivery').status == 'ignored'
        assert db.query(storage.CreditLedger).count() == 0
    monkeypatch.setenv('CASHFREE_ENABLED', '1')
    monkeypatch.setattr(payments, '_remote', lambda method, path, payload=None: {
        'order_id': 'cf_order_example', 'order_amount': 199, 'order_currency': 'INR', 'order_status': 'PAID'})
    assert payments.handle_webhook(body, signature, timestamp, 'disabled-delivery')['status'] == 'captured'


def test_dashboard_test_event_is_acknowledged_without_order_lookup(payment_db, monkeypatch):
    body = b'{"type":"WEBHOOK_TEST","test":true}'
    signature, timestamp = signed(body)
    monkeypatch.setattr(payments, '_remote', lambda *args, **kwargs: pytest.fail('dashboard test must not call Cashfree'))
    assert payments.handle_webhook(body, signature, timestamp, 'dashboard-delivery') == {
        'status': 'ignored', 'reason': 'dashboard_test'}
    with storage.session() as db:
        assert db.get(storage.PaymentWebhookEvent, 'dashboard-delivery').status == 'ignored'
        assert db.query(storage.CreditLedger).count() == 0


def test_unknown_signed_payment_is_not_silently_ignored(payment_db, monkeypatch):
    body = json.dumps({'type': 'PAYMENT_SUCCESS_WEBHOOK', 'data': {'order': {'order_id': 'cf_unknown_order', 'order_status': 'PAID'},
        'payment': {'cf_payment_id': 'cf_unknown_payment', 'payment_status': 'SUCCESS'}}}).encode()
    signature, timestamp = signed(body)
    monkeypatch.setattr(payments, '_remote', lambda method, path, payload=None: {
        'order_id': 'cf_unknown_order', 'order_amount': 199, 'order_currency': 'INR', 'order_status': 'PAID'})
    with pytest.raises(payments.PaymentError, match='not found'):
        payments.handle_webhook(body, signature, timestamp, 'unknown-delivery')
    with storage.session() as db:
        assert db.get(storage.PaymentWebhookEvent, 'unknown-delivery').status == 'failed'


def test_payment_order_uses_server_pricing_and_idempotency(payment_db, monkeypatch):
    calls = []
    monkeypatch.setattr(payments, '_remote', lambda method, path, payload=None: (calls.append(payload) or {
        'order_id': 'cf_order_server', 'payment_session_id': 'session_server'}))
    first = payments.create_order(payment_db, 'pro', 'request-key-2')
    second = payments.create_order(payment_db, 'pro', 'request-key-2')
    assert first['amount_paise'] == 49900 and first['credits'] == 1000
    assert second['cashfree_order_id'] == 'cf_order_server'
    assert len(calls) == 1 and calls[0]['order_amount'] == 499


def test_live_or_disabled_cashfree_credentials_are_rejected(monkeypatch):
    monkeypatch.setenv('CASHFREE_ENABLED', '1')
    monkeypatch.setenv('CASHFREE_MODE', 'production')
    with pytest.raises(payments.PaymentError, match='disabled'):
        payments.create_order('user', 'starter', 'request-key-3')


def test_cancelled_order_is_recorded_without_credit_allocation(payment_db):
    add_order(payment_db)
    assert payments.cancel_order(payment_db, 'cf_order_example')['status'] == 'cancelled'
    with storage.session() as db:
        order = db.query(storage.PaymentOrder).one()
        assert order.status == 'cancelled'
        assert db.query(storage.CreditLedger).count() == 0
