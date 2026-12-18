"""SQLAlchemy model for user-isolated anomaly notifications (`notifications`)."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import backref, relationship

from app.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger,
        ForeignKey("app_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    anomaly_id = Column(
        BigInteger,
        ForeignKey("anomaly_scores.id", ondelete="CASCADE"),
        nullable=False,
    )
    category = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)
    read_at = Column(DateTime(6), nullable=True)

    owner = relationship(
        "AppUser",
        backref=backref("notifications", cascade="all, delete-orphan", passive_deletes=True),
    )
    anomaly = relationship("AnomalyScore", backref="notifications")

    __table_args__ = (
        UniqueConstraint("user_id", "anomaly_id", name="uq_notifications_user_anomaly"),
        Index("idx_notifications_user_id", "user_id"),
        Index("idx_notifications_is_read", "is_read"),
    )
