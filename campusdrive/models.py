from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint
)

from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column
)


class Plan(StrEnum):
    FREE = "free"
    PRO = "pro"

    @property
    def quota_bytes(self) -> int:
        return (
            100_000_000
            if self == Plan.FREE
            else 1_000_000_000
        )


class Role(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class Base(DeclarativeBase):
    pass


class Tenant(Base):

    __tablename__ = "tenants"

    __table_args__ = (
        CheckConstraint("plan IN ('free', 'pro')"),
        CheckConstraint("used_bytes >= 0"),
        CheckConstraint(
            "used_bytes <= CASE plan "
            "WHEN 'free' THEN 100000000 ELSE 1000000000 END"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    slug: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(120), nullable=False
    )

    plan: Mapped[str] = mapped_column(
        String(8), nullable=False
    )

    used_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )

    @property
    def quota_bytes(self) -> int:
        return Plan(self.plan).quota_bytes


class User(Base):

    __tablename__ = "users"

    __table_args__ = (
        UniqueConstraint("tenant_id", "email"),
        CheckConstraint("role IN ('admin', 'member')"),
    )

    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("tenants.id"), primary_key=True
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    email: Mapped[str] = mapped_column(
        String(254), nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(8), nullable=False
    )


class FileRecord(Base):

    __tablename__ = "files"

    __table_args__ = (
        UniqueConstraint("tenant_id", "filename"),
        CheckConstraint("size_bytes >= 0"),
        CheckConstraint("version >= 1"),
    )

    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("tenants.id"), primary_key=True
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )

    version: Mapped[int] = mapped_column(
        nullable=False, default=1
    )


class FileVersion(Base):

    __tablename__ = "file_versions"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "file_id"],
            ["files.tenant_id", "files.id"],
            ondelete="CASCADE"
        ),
        CheckConstraint("version >= 1"),
        CheckConstraint("size_bytes >= 0"),
        CheckConstraint("created_at >= 0"),
    )

    tenant_id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    file_id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    version: Mapped[int] = mapped_column(
        primary_key=True
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )

    created_at: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )


class RevokedLink(Base):

    __tablename__ = "revoked_links"

    __table_args__ = (
        CheckConstraint("expires_at >= 0"),
    )

    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("tenants.id"), primary_key=True
    )

    link_id: Mapped[str] = mapped_column(
        String(36), primary_key=True
    )

    expires_at: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )


class LoginLimit(Base):

    __tablename__ = "login_limits"

    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("tenants.id"), primary_key=True
    )

    window_start: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )

    attempts: Mapped[int] = mapped_column(
        nullable=False
    )