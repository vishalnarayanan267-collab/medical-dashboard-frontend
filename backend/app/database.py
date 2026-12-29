from functools import lru_cache
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from .config import get_settings


@event.listens_for(Session, "after_begin")
def _apply_company_context(session, transaction, connection):
    company_id = session.info.get("company_id")
    if company_id:
        connection.execute(
            text("SELECT set_config('app.current_company_id', :company_id, true)"),
            {"company_id": str(company_id)},
        )


def _engine_options() -> dict:
    """Small serverless pool compatible with Supabase transaction pooling."""
    return {
        "pool_size": 1,
        "max_overflow": 0,
        "pool_timeout": 10,
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": {"prepare_threshold": None},
    }


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")
    # A single connection per warm serverless instance avoids multiplying
    # SQLAlchemy's default 5+10 pool across Vercel function instances.
    return create_engine(settings.database_url, **_engine_options())


@lru_cache
def get_session_factory():
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db: Session = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def check_database() -> None:
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
