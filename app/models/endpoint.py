from sqlalchemy import (
    Column,
    BigInteger,
    String,
    Float,
    DateTime,
    Boolean,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import backref, relationship

from app.database import Base


class Endpoint(Base):
    __tablename__ = "endpoints"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True)
    path = Column(String(255), nullable=False)
    method = Column(String(10), nullable=False)
    first_seen = Column(DateTime(6), nullable=False)
    last_seen = Column(DateTime(6), nullable=False)
    request_count = Column(BigInteger, default=0, nullable=False)
    avg_latency_ms = Column(Float, default=0.0, nullable=False)
    error_rate = Column(Float, default=0.0, nullable=False)  # ratio of 4xx+5xx
    is_active = Column(Boolean, default=True, nullable=False)

    owner = relationship(
        "AppUser",
        backref=backref("endpoints", cascade="all, delete-orphan", passive_deletes=True),
    )

    __table_args__ = (
        Index("uq_user_endpoint_method", "user_id", "path", "method", unique=True),
        Index("idx_endpoints_user_id", "user_id"),
        Index("idx_path", "path"),
    )