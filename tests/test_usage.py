import pytest

from codepulse import storage
from codepulse.inference import ModelUnavailable, generate, operation_scope
from codepulse.usage import CreditLimitExceeded, reserve_attempt, settle_attempt, usage_snapshot


@pytest.fixture
def usage_db(tmp_path, monkeypatch):
    monkeypatch.setenv('CODEPULSE_DATABASE_URL', f'sqlite:///{tmp_path / "usage.db"}')
    monkeypatch.setenv('CODEPULSE_PLAN_FREE_CREDITS', '100')
    monkeypatch.setenv('CODEPULSE_PLAN_FREE_DAILY_CREDITS', '100')
    storage.database.cache_clear()
    storage.migrate()
    user = storage.User(email='usage@example.test', password='x')
    with storage.session() as db:
        db.add(user)
        db.commit()
        user_id = user.id
    yield user_id
    storage.database.cache_clear()


def test_usage_is_idempotent_and_settles_actual_tokens(usage_db):
    first = reserve_attempt(usage_db, 'groq', 'model', 'hello', 20, 'operation-1', 0)
    duplicate = reserve_attempt(usage_db, 'groq', 'model', 'hello', 20, 'operation-1', 0)
    assert first.credits == duplicate.credits
    settle_attempt(first, {'prompt_tokens': 2, 'generated_tokens': 3})
    with storage.session() as db:
        assert db.query(storage.AiUsage).one().status == 'success'
        assert db.query(storage.CreditLedger).one().status == 'success'
    assert usage_snapshot(usage_db)['monthly_consumed_credits'] == 1


def test_rate_limit_releases_reservation_without_charge(usage_db):
    before = usage_snapshot(usage_db)['available_credits']
    reservation = reserve_attempt(usage_db, 'groq', 'model', 'hello', 20, 'operation-2', 0)
    settle_attempt(reservation, error=ModelUnavailable('Groq rate limit reached (HTTP 429; request_id=test)'))
    assert usage_snapshot(usage_db)['available_credits'] == before
    with storage.session() as db:
        assert db.query(storage.AiUsage).one().status == 'rate_limited'


def test_credit_limit_blocks_before_provider(usage_db, monkeypatch):
    monkeypatch.setenv('CODEPULSE_PLAN_FREE_CREDITS', '1')
    monkeypatch.setenv('CODEPULSE_PLAN_FREE_DAILY_CREDITS', '1')
    with pytest.raises(CreditLimitExceeded):
        reserve_attempt(usage_db, 'groq', 'model', 'x' * 4000, 1000, 'operation-3', 0)


def test_recovered_job_scope_does_not_charge_same_ai_operation_twice(usage_db, monkeypatch):
    monkeypatch.setenv('CODEPULSE_AI_PROVIDER', 'groq')
    monkeypatch.setenv('GROQ_API_KEY', 'test-key')
    monkeypatch.setattr('codepulse.inference._generate_groq', lambda *args, **kwargs: {
        'text': 'ok', 'prompt_tokens': 2, 'completion_tokens': 3, 'generated_tokens': 3})
    before = usage_snapshot(usage_db)['available_credits']
    with operation_scope('durable-work-item'):
        generate('stable prompt', user_id=usage_db, max_tokens=20, timeout=5)
    with operation_scope('durable-work-item'):
        generate('stable prompt', user_id=usage_db, max_tokens=20, timeout=5)
    assert usage_snapshot(usage_db)['available_credits'] == before - 1
    with storage.session() as db:
        assert db.query(storage.AiUsage).count() == 1
