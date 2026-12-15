import hashlib
import hmac
import json

import pytest

from codepulse import payments, storage


@pytest.fixture
def payment_db(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', f'sqlite:///{tmp_path / "payments.db"}')
    monkeypatch.setenv('CODEPULSE_RAZORPAY_ENABLED', '1')
    monkeypatch.setenv('CODEPULSE_RAZORPAY_MODE', 'test')
    monkeypatch.setenv('RAZORPAY_KEY_ID', 'rzp_test_example')
    monkeypatch.setenv('RAZORPAY_KEY_SECRET', 'key-secret')
    monkeypatch.setenv('RAZORPAY_WEBHOOK_SECRET', 'webhook-secret')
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
                                     razorpay_order_id='order_example', plan=plan,
                                     amount_paise=pricing['amount_paise'], credits=pricing['credits'])
        db.add(order)
        db.commit()


def test_payment_allocation_is_transactional_and_idempotent(payment_db):
    add_order(payment_db)
    first, allocated = payments._allocate('order_example', 'pay_example')
    second, duplicate = payments._allocate('order_example', 'pay_example')
    assert allocated is True
    assert duplicate is False
    assert first.status == second.status == 'captured'
    with storage.session() as db:
        account = db.get(storage.CreditAccount, payment_db)
        ledger = db.query(storage.CreditLedger).one()
        assert account.plan == 'starter'
        assert account.credits_remaining == 305
        assert ledger.credits == 300 and ledger.status == 'payment_captured'


def test_webhook_signature_and_duplicate_delivery(payment_db):
    add_order(payment_db)
    body = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': {
        'id': 'pay_webhook', 'order_id': 'order_example', 'status': 'captured'}}}}).encode()
    signature = hmac.new(b'webhook-secret', body, hashlib.sha256).hexdigest()
    assert payments.handle_webhook(body, signature, 'delivery-1')['status'] == 'captured'
    assert payments.handle_webhook(body, signature, 'delivery-1')['status'] == 'duplicate'
    with storage.session() as db:
        assert db.query(storage.CreditLedger).count() == 1


def test_invalid_webhook_does_not_allocate(payment_db):
    add_order(payment_db)
    body = b'{"event":"payment.captured"}'
    with pytest.raises(payments.PaymentError, match='signature'):
        payments.handle_webhook(body, 'invalid', 'delivery-invalid')
    with storage.session() as db:
        assert db.query(storage.CreditLedger).count() == 0


def test_payment_order_uses_server_pricing_and_idempotency(payment_db, monkeypatch):
    calls = []
    monkeypatch.setattr(payments, '_remote', lambda method, path, payload=None: (calls.append(payload) or {'id': 'order_server'}))
    first = payments.create_order(payment_db, 'pro', 'request-key-2')
    second = payments.create_order(payment_db, 'pro', 'request-key-2')
    assert first['amount_paise'] == 49900 and first['credits'] == 1000
    assert second['razorpay_order_id'] == 'order_server'
    assert len(calls) == 1


def test_live_or_disabled_razorpay_credentials_are_rejected(monkeypatch):
    monkeypatch.setenv('CODEPULSE_RAZORPAY_ENABLED', '1')
    monkeypatch.setenv('RAZORPAY_KEY_ID', 'rzp_live_never')
    with pytest.raises(payments.PaymentError, match='disabled'):
        payments.create_order('user', 'starter', 'request-key-3')


def test_cancelled_order_is_recorded_without_credit_allocation(payment_db):
    add_order(payment_db)
    assert payments.cancel_order(payment_db, 'order_example')['status'] == 'cancelled'
    with storage.session() as db:
        order = db.query(storage.PaymentOrder).one()
        assert order.status == 'cancelled'
        assert db.query(storage.CreditLedger).count() == 0
