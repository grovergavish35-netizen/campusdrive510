import re
import unicodedata
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from .models import Plan, Role
from .share_tokens import MAX_SHARE_TTL_SECONDS


Slug = Annotated[
    str,
    Field(
        min_length=3,
        max_length=64,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
    )
]

Password = Annotated[
    str,
    Field(min_length=12, max_length=128)
]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(RequestModel):

    email: Annotated[
        str,
        Field(min_length=3, max_length=254)
    ]

    password: Password

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        value = value.strip().lower()

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+$",
            value
        ):
            raise ValueError("Provide a valid email address")

        return value


class TenantCreate(RequestModel):

    slug: Slug

    name: Annotated[
        str,
        Field(min_length=1, max_length=120)
    ]

    plan: Plan = Plan.FREE

    admin: Credentials

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Tenant name is required")

        return value.strip()


class LoginRequest(Credentials):
    tenant_slug: Slug


class UserCreate(Credentials):
    role: Role = Role.MEMBER


class OutputModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TenantOut(OutputModel):

    id: str
    slug: str
    name: str
    plan: Plan
    used_bytes: int
    quota_bytes: int


class UserOut(OutputModel):

    id: str
    tenant_id: str
    email: str
    role: Role


class TenantCreated(BaseModel):

    tenant: TenantOut
    admin: UserOut


class TokenOut(BaseModel):

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class FileOut(OutputModel):

    id: str
    tenant_id: str
    filename: str
    version: int
    size_bytes: int


class VersionOut(OutputModel):

    tenant_id: str
    file_id: str
    version: int
    size_bytes: int
    created_at: int


class ShareCreate(RequestModel):

    expires_in: Annotated[
        int,
        Field(
            strict=True,
            ge=1,
            le=MAX_SHARE_TTL_SECONDS
        )
    ] = 3600


class ShareOut(BaseModel):

    link_id: str
    file_id: str
    version: int
    token: str
    expires_at: int
    download_url: str


def validate_filename(filename: str | None) -> str:

    if filename is None:
        raise ValueError("A filename is required")

    filename = unicodedata.normalize("NFC", filename)

    if (
        not filename.strip()
        or filename in {".", ".."}
        or len(filename) > 255
        or "/" in filename
        or "\\" in filename
        or any(
            unicodedata.category(character).startswith("C")
            for character in filename
        )
    ):
        raise ValueError("Invalid filename")

    return filename