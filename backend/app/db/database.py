"""Database connection and tables. SQLite for local development; PostgreSQL in production (DATABASE_URL)."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    origin: Mapped[str] = mapped_column(String(200), default="")
    destination: Mapped[str] = mapped_column(String(200), default="")
    start_date: Mapped[str] = mapped_column(String(10), default="")
    end_date: Mapped[str] = mapped_column(String(10), default="")
    budget: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    final_status: Mapped[str] = mapped_column(String(40), default="")
    state_json: Mapped[str] = mapped_column(Text)  # the whole plan, encoded by serialize.py
    history_json: Mapped[str] = mapped_column(Text, default="[]")  # earlier versions, for undo
    focus_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="trip", cascade="all, delete-orphan", order_by="ChatMessage.id"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trip_id: Mapped[str] = mapped_column(String(32), ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    action: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    trip: Mapped[Trip] = relationship(back_populates="messages")


_engine = None
_session_factory = None


def configure(url: str) -> None:
    """Connects to a database and creates any missing tables. Tests point this at a temporary file."""
    global _engine, _session_factory
    if url.startswith("postgres://"):  # some hosts give this older form; SQLAlchemy needs postgresql://
        url = "postgresql://" + url[len("postgres://"):]
    is_sqlite = url.startswith("sqlite")
    # The planner thread and web requests may write at the same moment: wait up to 15 s instead of failing.
    connect_args = {"check_same_thread": False, "timeout": 15} if is_sqlite else {}
    _engine = create_engine(url, connect_args=connect_args, future=True, pool_pre_ping=not is_sqlite)
    if is_sqlite:
        @event.listens_for(_engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    Base.metadata.create_all(_engine)


def session() -> Session:
    if _session_factory is None:
        configure(settings.database_url)
    return _session_factory()
