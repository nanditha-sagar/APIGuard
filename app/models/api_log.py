from sqlalchemy import (
    Column,
    BigInteger,
    String,
    SmallInteger,
    Float,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    Text,
    Index,
    func,
)
from sqlalchemy.orm import backref, relationship

from app.database import Base


class ApiLog(Base):
    __tablename__ = "api_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True)
    method = Column(String(10), nullable=False)
    endpoint = Column(String(255), nullable=False)
    status_code = Column(SmallInteger, nullable=False)
    latency_ms = Column(Float, nullable=False)
    payload_size_bytes = Column(Integer, default=0, nullable=False)
    request_hour = Column(Integer, nullable=False)  # 0-23
    request_timestamp = Column(DateTime(6), nullable=False)
    ip_address = Column(String(64), nullable=True)
    request_headers = Column(JSON, nullable=True)
    payload_preview = Column(Text, nullable=True)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)

    # Relationships
    owner = relationship(
        "AppUser",
        backref=backref("api_logs", cascade="all, delete-orphan", passive_deletes=True),
    )
    anomaly_scores = relationship("AnomalyScore", back_populates="log", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_api_logs_user_id", "user_id"),
        Index("idx_api_logs_user_ts", "user_id", "request_timestamp"),
        Index("idx_api_logs_user_endpoint", "user_id", "endpoint", "method"),
        Index("idx_endpoint", "endpoint"),
        Index("idx_status", "status_code"),
        Index("idx_ts", "request_timestamp"),
        Index("idx_method", "method"),
    )