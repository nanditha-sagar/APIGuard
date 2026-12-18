"""SQLAlchemy model for authenticated application users (`app_users`)."""

from sqlalchemy import BigInteger, Boolean, Column, DateTime, String, func

from app.database import Base


class AppUser(Base):
    __tablename__ = "app_users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(6), default=func.current_timestamp(), nullable=False)
    updated_at = Column(
        DateTime(6),
        default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
        nullable=False,
    )
