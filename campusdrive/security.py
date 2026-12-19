from dataclasses import dataclass
import time
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError
)

import jwt

from .config import Settings
from .errors import unauthorized
from .models import Role, User


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: str
    tenant_id: str
    role: Role


def hash_password(password: str) -> str:
    return PasswordHasher().hash(password)


def verify_password(
    password: str,
    password_hash: str
) -> bool:

    try:
        return PasswordHasher().verify(
            password_hash,
            password
        )

    except (InvalidHashError, VerificationError):
        return False


def issue_token(user: User, settings: Settings) -> str:

    now = int(time.time())

    return jwt.encode(
        {
            "user_id": user.id,
            "tenant_id": user.tenant_id,
            "role": user.role,
            "iat": now,
            "exp": now + settings.token_ttl_seconds,
            "iss": "campusdrive",
            "aud": "campusdrive-api",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def decode_token(
    token: str,
    settings: Settings
) -> Principal:

    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer="campusdrive",
            audience="campusdrive-api",
            options={
                "require": [
                    "user_id",
                    "tenant_id",
                    "role",
                    "iat",
                    "exp",
                    "iss",
                    "aud"
                ]
            },
        )

        user_id = str(UUID(claims["user_id"]))
        tenant_id = str(UUID(claims["tenant_id"]))

        return Principal(
            user_id,
            tenant_id,
            Role(claims["role"])
        )

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        AttributeError,
        KeyError
    ):
        raise unauthorized() from None