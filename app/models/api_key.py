"""SQLAlchemy model for user-owned API keys (`api_keys`)."""

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import backref, relationship

from app.database import Base


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger,
        ForeignKey("app_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name = Column(String(100), nullable=False)
    key_prefix = Column(String(24), nullable=False)
    key_hash = Column(String(64), nullable=False, unique=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)
    last_used_at = Column(DateTime(6), nullable=True)
    revoked_at = Column(DateTime(6), nullable=True)

    owner = relationship(
        "AppUser",
        backref=backref("api_keys", cascade="all, delete-orphan", passive_deletes=True),
    )

    __table_args__ = (
        Index("idx_api_keys_user_id", "user_id"),
        Index("idx_api_keys_prefix", "key_prefix"),
    )
