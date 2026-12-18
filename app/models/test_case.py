from sqlalchemy import (
    Column,
    BigInteger,
    String,
    Text,
    JSON,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.orm import backref, relationship

from app.database import Base


class GeneratedTestCase(Base):
    __tablename__ = "generated_test_cases"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True)
    anomaly_id = Column(BigInteger, ForeignKey("anomaly_scores.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    test_type = Column(String(50), nullable=False)  # load, negative, boundary, security, smoke
    suggested_request = Column(JSON, nullable=False)  # {method, endpoint, headers, body, expected_status}
    priority = Column(String(10), default="medium", nullable=False)  # low | medium | high
    status = Column(String(20), default="suggested", nullable=False)  # suggested | accepted | dismissed
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)

    # Relationships
    owner = relationship(
        "AppUser",
        backref=backref("generated_test_cases", cascade="all, delete-orphan", passive_deletes=True),
    )
    anomaly = relationship("AnomalyScore", back_populates="test_cases")

    __table_args__ = (
        Index("idx_test_cases_user_id", "user_id"),
        Index("idx_anomaly", "anomaly_id"),
        Index("idx_status", "status"),
    )