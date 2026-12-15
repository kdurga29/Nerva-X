"""SQLAlchemy storage shared by local SQLite and production PostgreSQL."""
import os
import time
import uuid
from functools import lru_cache
from sqlalchemy import create_engine, Column, String, Text, Float, ForeignKey, Integer, Boolean, UniqueConstraint, Index, event, select, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()

# Runtime access for tables whose needs differ from normal application DML.
# The migration role grants ordinary application tables CRUD access, while
# account-recovery/identity data intentionally omits UPDATE and schema_version
# is read-only at runtime.
RUNTIME_TABLE_PRIVILEGES = {
    'users': ('SELECT', 'INSERT', 'UPDATE'),
    'sessions': ('SELECT', 'INSERT', 'DELETE'),
    'projects': ('SELECT', 'INSERT', 'UPDATE', 'DELETE'),
    'snapshots': ('SELECT', 'INSERT'),
    'jobs': ('SELECT', 'INSERT', 'UPDATE'),
    'patches': ('SELECT', 'INSERT', 'UPDATE'),
    'work_items': ('SELECT', 'INSERT', 'UPDATE'),
    'recovery_codes': ('SELECT', 'INSERT', 'DELETE'),
    'oauth_identities': ('SELECT', 'INSERT', 'DELETE'),
    'schema_version': ('SELECT',),
    'credit_accounts': ('SELECT', 'INSERT', 'UPDATE'),
    'ai_usage': ('SELECT', 'INSERT', 'UPDATE'),
    'credit_ledger': ('SELECT', 'INSERT', 'UPDATE'),
    'ai_spending_limits': ('SELECT', 'INSERT', 'UPDATE'),
    'payment_orders': ('SELECT', 'INSERT', 'UPDATE'),
    'payment_webhook_events': ('SELECT', 'INSERT', 'UPDATE'),
    'github_webhook_deliveries': ('SELECT', 'INSERT', 'UPDATE'),
    'pull_request_analyses': ('SELECT', 'INSERT', 'UPDATE'),
    'sandbox_credit_accounts': ('SELECT', 'INSERT', 'UPDATE'),
    'sandbox_credit_ledger': ('SELECT', 'INSERT', 'UPDATE'),
    'account_deletion_requests': ('SELECT', 'INSERT'),
}


def identifier():
    return uuid.uuid4().hex


class SchemaVersion(Base):
    __tablename__ = 'schema_version'
    version = Column(Integer, primary_key=True)


class User(Base):
    __tablename__ = 'users'
    id = Column(String(32), primary_key=True, default=identifier)
    email = Column(String(254), unique=True, nullable=False)
    password = Column(Text, nullable=False)
    preferences = Column(Text, nullable=False, default='{}')


class LoginSession(Base):
    __tablename__ = 'sessions'
    digest = Column(String(64), primary_key=True)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    expires = Column(Float, nullable=False)


class Project(Base):
    __tablename__ = 'projects'
    id = Column(String(32), primary_key=True, default=identifier)
    owner = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    created = Column(Float, default=time.time, nullable=False)


class Snapshot(Base):
    __tablename__ = 'snapshots'
    id = Column(String(32), primary_key=True, default=identifier)
    project_id = Column(String(32), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    label = Column(String(160), nullable=False)
    files = Column(Text, nullable=False)
    repository_url = Column(String(300))
    repository_full_name = Column(String(200))
    repository_ref = Column(String(160))
    repository_sha = Column(String(64))
    created = Column(Float, default=time.time, nullable=False)


class Job(Base):
    __tablename__ = 'jobs'
    id = Column(String(32), primary_key=True, default=identifier)
    project_id = Column(String(32), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    snapshot_id = Column(String(32), ForeignKey('snapshots.id', ondelete='CASCADE'), nullable=False)
    state = Column(String(20), default='queued', nullable=False)
    progress = Column(Integer, default=0, nullable=False)
    message = Column(Text, default='Queued', nullable=False)
    result = Column(Text)
    created = Column(Float, default=time.time, nullable=False)


class Patch(Base):
    __tablename__ = 'patches'
    id = Column(String(32), primary_key=True, default=identifier)
    project_id = Column(String(32), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    snapshot_id = Column(String(32), ForeignKey('snapshots.id', ondelete='CASCADE'), nullable=False)
    path = Column(String(500), nullable=False)
    original = Column(Text, nullable=False)
    corrected = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    diff = Column(Text, nullable=False)
    state = Column(String(20), default='proposed', nullable=False)
    verification = Column(Text)
    created = Column(Float, default=time.time, nullable=False)


class RecoveryCode(Base):
    __tablename__ = 'recovery_codes'
    digest = Column(String(64), primary_key=True)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    expires = Column(Float, nullable=False)


class OAuthIdentity(Base):
    __tablename__ = 'oauth_identities'
    __table_args__ = (
        UniqueConstraint('provider', 'subject', name='uq_oauth_provider_subject'),
        UniqueConstraint('user_id', 'provider', name='uq_oauth_user_provider'),
    )
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = Column(String(16), nullable=False)
    subject = Column(String(255), nullable=False)
    email = Column(String(254))
    email_verified = Column(Boolean, nullable=False, default=False)
    created = Column(Float, nullable=False, default=time.time)


class WorkItem(Base):
    """Durable payload/result; Redis contains only wake-up IDs and leases."""
    __tablename__ = 'work_items'
    id = Column(String(32), primary_key=True, default=identifier)
    project_id = Column(String(32), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    owner = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    kind = Column(String(24), nullable=False)
    payload = Column(Text, nullable=False)
    state = Column(String(20), nullable=False, default='queued', index=True)
    progress = Column(Integer, nullable=False, default=0)
    message = Column(Text, nullable=False, default='Waiting for a background worker')
    result = Column(Text)
    error = Column(Text)
    events = Column(Text, nullable=False, default='[]')
    created = Column(Float, nullable=False, default=time.time)
    updated = Column(Float, nullable=False, default=time.time)
    lease = Column(String(64))
    lease_until = Column(Float, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)
    timeout = Column(Integer, nullable=False, default=180)


class CreditAccount(Base):
    __tablename__ = 'credit_accounts'
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    plan = Column(String(16), nullable=False, default='free')
    credits_remaining = Column(Integer, nullable=False, default=0)
    daily_used = Column(Integer, nullable=False, default=0)
    monthly_used = Column(Integer, nullable=False, default=0)
    daily_period = Column(String(10), nullable=False)
    monthly_period = Column(String(7), nullable=False)


class AiUsage(Base):
    __tablename__ = 'ai_usage'
    __table_args__ = (UniqueConstraint('user_id', 'operation_id', 'attempt', name='uq_ai_usage_attempt'),)
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    operation_id = Column(String(64), nullable=False)
    attempt = Column(Integer, nullable=False)
    provider = Column(String(24), nullable=False)
    model = Column(String(160), nullable=False)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    estimated_cost = Column(Float, nullable=False, default=0)
    credits = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default='pending')
    error = Column(Text)
    created = Column(Float, nullable=False, default=time.time)


class CreditLedger(Base):
    __tablename__ = 'credit_ledger'
    __table_args__ = (UniqueConstraint('user_id', 'operation_id', 'attempt', name='uq_credit_ledger_attempt'),)
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    operation_id = Column(String(64), nullable=False)
    attempt = Column(Integer, nullable=False)
    credits = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default='reserved')
    created = Column(Float, nullable=False, default=time.time)


class AiSpendingLimit(Base):
    __tablename__ = 'ai_spending_limits'
    key = Column(String(16), primary_key=True)
    period = Column(String(7), nullable=False)
    reserved_cost = Column(Float, nullable=False, default=0)


class PaymentOrder(Base):
    __tablename__ = 'payment_orders'
    __table_args__ = (
        UniqueConstraint('razorpay_order_id', name='uq_payment_razorpay_order'),
        UniqueConstraint('user_id', 'idempotency_key', name='uq_payment_user_idempotency'),
        Index('uq_payment_cashfree_order', 'cashfree_order_id', unique=True),
    )
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    idempotency_key = Column(String(80), nullable=False)
    razorpay_order_id = Column(String(80), nullable=False)
    plan = Column(String(16), nullable=False)
    amount_paise = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False, default='INR')
    credits = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False, default='created')
    razorpay_payment_id = Column(String(80))
    # Added in migration 9; legacy Razorpay columns remain read-only history.
    cashfree_order_id = Column(String(80), nullable=True)
    cashfree_payment_session_id = Column(String(240), nullable=True)
    cashfree_payment_id = Column(String(120), nullable=True)
    payment_environment = Column(String(16), nullable=True)
    created = Column(Float, nullable=False, default=time.time)
    updated = Column(Float, nullable=False, default=time.time)


class PaymentWebhookEvent(Base):
    __tablename__ = 'payment_webhook_events'
    event_id = Column(String(160), primary_key=True)
    event = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, default='received')
    created = Column(Float, nullable=False, default=time.time)


class SandboxCreditAccount(Base):
    __tablename__ = 'sandbox_credit_accounts'
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    credits_remaining = Column(Integer, nullable=False, default=0)
    total_credited = Column(Integer, nullable=False, default=0)
    created = Column(Float, nullable=False, default=time.time)
    updated = Column(Float, nullable=False, default=time.time)


class SandboxCreditLedger(Base):
    __tablename__ = 'sandbox_credit_ledger'
    __table_args__ = (UniqueConstraint('user_id', 'operation_id', 'attempt', name='uq_sandbox_credit_ledger_attempt'),)
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    operation_id = Column(String(64), nullable=False)
    attempt = Column(Integer, nullable=False)
    credits = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False, default='sandbox_payment_captured')
    created = Column(Float, nullable=False, default=time.time)


class AccountDeletionRequest(Base):
    __tablename__ = 'account_deletion_requests'
    id = Column(String(32), primary_key=True, default=identifier)
    user_id = Column(String(32), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    email_snapshot = Column(String(254), nullable=False)
    reason = Column(Text)
    status = Column(String(20), nullable=False, default='pending')
    created = Column(Float, nullable=False, default=time.time)


class GithubWebhookDelivery(Base):
    __tablename__ = 'github_webhook_deliveries'
    delivery_id = Column(String(160), primary_key=True)
    event = Column(String(40), nullable=False)
    status = Column(String(20), nullable=False, default='received')
    created = Column(Float, nullable=False, default=time.time)


class PullRequestAnalysis(Base):
    __tablename__ = 'pull_request_analyses'
    __table_args__ = (UniqueConstraint('repository_full_name', 'number', 'head_sha', name='uq_pr_analysis_revision'),)
    id = Column(String(32), primary_key=True, default=identifier)
    project_id = Column(String(32), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    repository_full_name = Column(String(200), nullable=False)
    number = Column(Integer, nullable=False)
    title = Column(String(300), nullable=False, default='')
    action = Column(String(24), nullable=False)
    base_sha = Column(String(64), nullable=False)
    head_sha = Column(String(64), nullable=False)
    state = Column(String(20), nullable=False, default='queued')
    summary = Column(Text)
    result = Column(Text)
    comment_url = Column(String(500))
    error = Column(Text)
    attempts = Column(Integer, nullable=False, default=0)
    next_retry = Column(Float, nullable=False, default=0)
    expires = Column(Float, nullable=False, default=0)
    created = Column(Float, nullable=False, default=time.time)
    updated = Column(Float, nullable=False, default=time.time)


@lru_cache(maxsize=4)
def database(url=None):
    url = url or database_url()
    sqlite = str(url).startswith('sqlite')
    engine = create_engine(url, pool_pre_ping=True,
                           hide_parameters=True,
                           connect_args={'check_same_thread': False, 'timeout': 15} if sqlite else {},
                           **({} if sqlite else {'pool_size':3, 'max_overflow':2, 'pool_timeout':10}))
    if sqlite:
        @event.listens_for(engine, 'connect')
        def sqlite_options(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute('PRAGMA journal_mode=WAL')
    return engine, sessionmaker(engine, expire_on_commit=False)


def migrate():
    """Ordered additive migrations; runtime credentials never need DDL privileges."""
    engine, _ = database()
    with engine.begin() as connection:
        if engine.dialect.name == 'postgresql':
            connection.execute(text('SELECT pg_advisory_xact_lock(379421807)'))
        SchemaVersion.__table__.create(connection, checkfirst=True)
        versions = set(connection.execute(select(SchemaVersion.version)).scalars())
        if 1 not in versions:
            excluded = {'recovery_codes', 'credit_accounts', 'ai_usage', 'credit_ledger', 'ai_spending_limits',
                        'payment_orders', 'payment_webhook_events',
                        'github_webhook_deliveries', 'pull_request_analyses',
                        'sandbox_credit_accounts', 'sandbox_credit_ledger',
                        'account_deletion_requests'}
            Base.metadata.create_all(connection, tables=[t for t in Base.metadata.sorted_tables if t.name not in excluded])
            connection.execute(SchemaVersion.__table__.insert().values(version=1))
        if 2 not in versions:
            RecoveryCode.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=2))
        if 3 not in versions:
            if 'created' not in {c['name'] for c in inspect(connection).get_columns('patches')}:
                connection.execute(text('ALTER TABLE patches ADD COLUMN created FLOAT'))
                connection.execute(text('UPDATE patches SET created=:now WHERE created IS NULL'), {'now':time.time()})
            connection.execute(SchemaVersion.__table__.insert().values(version=3))
        if 4 not in versions:
            OAuthIdentity.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=4))
        if 5 not in versions:
            existing = {c['name'] for c in inspect(connection).get_columns('snapshots')}
            for name, definition in (
                ('repository_url', 'VARCHAR(300)'),
                ('repository_full_name', 'VARCHAR(200)'),
                ('repository_ref', 'VARCHAR(160)'),
                ('repository_sha', 'VARCHAR(64)'),
            ):
                if name not in existing:
                    connection.execute(text(f'ALTER TABLE snapshots ADD COLUMN {name} {definition}'))
            connection.execute(SchemaVersion.__table__.insert().values(version=5))
        if 6 not in versions:
            for table in (CreditAccount, AiUsage, CreditLedger, AiSpendingLimit):
                table.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=6))
        if 7 not in versions:
            GithubWebhookDelivery.__table__.create(connection, checkfirst=True)
            PullRequestAnalysis.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=7))
        if 8 not in versions:
            PaymentOrder.__table__.create(connection, checkfirst=True)
            PaymentWebhookEvent.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=8))
        if 9 not in versions:
            existing_columns = {column['name'] for column in inspect(connection).get_columns('payment_orders')}
            for name, ddl in (('cashfree_order_id', 'VARCHAR(80)'),
                              ('cashfree_payment_session_id', 'VARCHAR(240)'),
                              ('cashfree_payment_id', 'VARCHAR(120)')):
                if name not in existing_columns:
                    connection.execute(text(f'ALTER TABLE payment_orders ADD COLUMN {name} {ddl}'))
            existing_indexes = {index['name'] for index in inspect(connection).get_indexes('payment_orders')}
            if 'uq_payment_cashfree_order' not in existing_indexes:
                Index('uq_payment_cashfree_order', PaymentOrder.__table__.c.cashfree_order_id,
                      unique=True).create(connection)
            connection.execute(SchemaVersion.__table__.insert().values(version=9))
        if 10 not in versions:
            existing_columns = {column['name'] for column in inspect(connection).get_columns('payment_orders')}
            if 'payment_environment' not in existing_columns:
                connection.execute(text('ALTER TABLE payment_orders ADD COLUMN payment_environment VARCHAR(16)'))
            SandboxCreditAccount.__table__.create(connection, checkfirst=True)
            SandboxCreditLedger.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=10))
        if 11 not in versions:
            existing_columns = {column['name'] for column in inspect(connection).get_columns('pull_request_analyses')}
            for name, ddl in (('attempts', 'INTEGER NOT NULL DEFAULT 0'),
                              ('next_retry', 'FLOAT NOT NULL DEFAULT 0'),
                              ('expires', 'FLOAT NOT NULL DEFAULT 0')):
                if name not in existing_columns:
                    connection.execute(text(f'ALTER TABLE pull_request_analyses ADD COLUMN {name} {ddl}'))
            connection.execute(SchemaVersion.__table__.insert().values(version=11))
        if 12 not in versions:
            AccountDeletionRequest.__table__.create(connection, checkfirst=True)
            connection.execute(SchemaVersion.__table__.insert().values(version=12))
        if engine.dialect.name == 'postgresql':
            _ensure_runtime_privileges(connection)


def _ensure_runtime_privileges(connection):
    """Grant narrowly scoped existing access and migration-owner defaults.

    This runs on every migration, not only when a schema version is first
    applied, so an already-versioned database with a missing grant is repaired.
    New objects inherit the same DML/sequence defaults as deploy/postgres-init.sh
    for the role that actually creates them; codepulse_app itself still cannot
    create schema objects or acquire elevated role attributes.
    """
    role_exists = connection.execute(
        text("SELECT 1 FROM pg_roles WHERE rolname='codepulse_app'")
    ).first()
    if not role_exists:
        return
    schema = connection.execute(text('SELECT current_schema()')).scalar_one()
    preparer = connection.dialect.identifier_preparer
    qualified_schema = preparer.quote(schema)
    inspector = inspect(connection)
    for table in inspector.get_table_names(schema=schema):
        qualified_table = preparer.quote(table)
        privileges = RUNTIME_TABLE_PRIVILEGES.get(table, ())
        grants = ', '.join(privileges)
        connection.exec_driver_sql(
            f'REVOKE ALL PRIVILEGES ON TABLE {qualified_schema}.{qualified_table} FROM codepulse_app'
        )
        if grants:
            connection.exec_driver_sql(
                f'GRANT {grants} ON TABLE {qualified_schema}.{qualified_table} TO codepulse_app'
            )
    sequence_names = connection.execute(text(
        'SELECT sequence_name FROM information_schema.sequences '
        'WHERE sequence_schema=:schema'
    ), {'schema': schema}).scalars()
    for sequence in sequence_names:
        qualified_sequence = preparer.quote(sequence)
        connection.exec_driver_sql(
            f'GRANT USAGE, SELECT ON SEQUENCE {qualified_schema}.{qualified_sequence} TO codepulse_app'
        )
    # ALTER DEFAULT PRIVILEGES only affects future objects owned by the current
    # migration principal in this schema; it does not give the app role DDL.
    connection.exec_driver_sql(
        f'ALTER DEFAULT PRIVILEGES IN SCHEMA {qualified_schema} '
        'REVOKE ALL ON TABLES FROM codepulse_app'
    )
    connection.exec_driver_sql(
        f'ALTER DEFAULT PRIVILEGES IN SCHEMA {qualified_schema} '
        'GRANT USAGE, SELECT ON SEQUENCES TO codepulse_app'
    )


def database_url():
    explicit = os.getenv('CODEPULSE_DATABASE_URL')
    if explicit:
        return explicit
    if os.getenv('CODEPULSE_DB_HOST'):
        return URL.create('postgresql+psycopg', username=os.environ['CODEPULSE_DB_USER'],
                          password=os.environ['CODEPULSE_DB_PASSWORD'], host=os.environ['CODEPULSE_DB_HOST'],
                          port=int(os.getenv('CODEPULSE_DB_PORT','5432')),
                          database=os.getenv('CODEPULSE_DB_NAME','codepulse'))
    return 'sqlite:///./codepulse.db'


def session():
    return database()[1]()


def lock_record(db, model, key):
    """Serialize admission/deletion across processes; call before reading quotas.

    SQLite ignores FOR UPDATE, so reserve its writer before the first read.
    PostgreSQL locks the stable owner/project row until commit or rollback.
    """
    if db.bind.dialect.name == 'sqlite':
        if not db.info.get('write_reserved'):
            db.connection().exec_driver_sql('BEGIN IMMEDIATE')
            db.info['write_reserved'] = True
        record = db.get(model, key)
        if record is not None:
            db.refresh(record)
        return record
    return db.scalar(select(model).where(model.id == key).with_for_update().execution_options(populate_existing=True))


def reserve_queue(db):
    """SQL-scoped global queue admission survives Redis restart/lock loss."""
    if db.bind.dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(379421808)'))
    elif not db.info.get('write_reserved'):
        db.connection().exec_driver_sql('BEGIN IMMEDIATE')
        db.info['write_reserved'] = True


if __name__ == '__main__':
    migrate()
