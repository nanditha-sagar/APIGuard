"""SQLAlchemy model for user-specific preferences and personalization memory."""

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, JSON, func
from sqlalchemy.orm import backref, relationship

from app.database import Base


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger,
        ForeignKey("app_users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    preferences = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)
    updated_at = Column(
        DateTime(6),
        default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
        nullable=False,
    )

    owner = relationship(
        "AppUser",
        backref=backref("preferences_record", cascade="all, delete-orphan", passive_deletes=True),
    )
