from sqlalchemy import (
    Column,
    BigInteger,
    Float,
    Boolean,
    String,
    DateTime,
    JSON,
    Index,
    ForeignKey,
    func,
)
from sqlalchemy.orm import backref, relationship

from app.database import Base


class AnomalyScore(Base):
    __tablename__ = "anomaly_scores"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True)
    log_id = Column(BigInteger, ForeignKey("api_logs.id", ondelete="CASCADE"), nullable=False)
    score = Column(Float, nullable=False)  # 0..1, higher = more anomalous
    is_anomaly = Column(Boolean, nullable=False)
    flags = Column(JSON, nullable=False)  # list of explainable flag strings
    model_version = Column(String(64), nullable=True)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)

    # Relationships
    owner = relationship(
        "AppUser",
        backref=backref("anomaly_scores", cascade="all, delete-orphan", passive_deletes=True),
    )
    log = relationship("ApiLog", back_populates="anomaly_scores")
    test_cases = relationship("GeneratedTestCase", back_populates="anomaly", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_anomaly_scores_user_id", "user_id"),
        Index("idx_anomaly_scores_user_created", "user_id", "created_at"),
        Index("idx_is_anomaly", "is_anomaly"),
        Index("idx_score", "score"),
        Index("idx_log", "log_id"),
    )