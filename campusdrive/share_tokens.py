from dataclasses import dataclass
from uuid import UUID, uuid4

import base64
import binascii
import hashlib
import hmac
import json
import re
import time

from .config import Settings
from .errors import APIError


MAX_SHARE_TTL_SECONDS = 7 * 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class ShareClaims:

    link_id: str
    tenant_id: str
    file_id: str
    version: int
    expires_at: int


def _encode(data: bytes) -> str:

    return (
        base64.urlsafe_b64encode(data)
        .decode("ascii")
        .rstrip("=")
    )


def _decode(value: str) -> bytes:

    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Invalid token encoding")

    padding = "=" * (-len(value) % 4)

    decoded = base64.b64decode(
        value + padding,
        altchars=b"-_",
        validate=True
    )

    if _encode(decoded) != value:
        raise ValueError("Non-canonical token encoding")

    return decoded


def _share_key(settings: Settings) -> bytes:

    return hmac.new(
        settings.jwt_secret.encode("utf-8"),
        b"campusdrive-share-links-v1",
        hashlib.sha256
    ).digest()


def _signature(
    payload: str,
    settings: Settings
) -> str:

    digest = hmac.new(
        _share_key(settings),
        payload.encode("ascii"),
        hashlib.sha256
    ).digest()

    return _encode(digest)


def share_not_found() -> APIError:

    return APIError(
        404,
        "share_not_found",
        "Share link not found"
    )


def share_gone() -> APIError:

    return APIError(
        410,
        "share_gone",
        "Share link expired or revoked"
    )


def issue_share_token(
    tenant_id: str,
    file_id: str,
    version: int,
    expires_in: int,
    settings: Settings,
    *,
    now: int | None = None
) -> str:

    if type(version) is not int or version < 1:

        raise ValueError(
            "Version must be a positive integer"
        )

    if (
        type(expires_in) is not int
        or expires_in < 1
        or expires_in > MAX_SHARE_TTL_SECONDS
    ):

        raise ValueError(
            "Share expiry must be between 1 second and 7 days"
        )

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    claims = {
        "link_id": str(uuid4()),
        "tenant_id": str(UUID(tenant_id)),
        "file_id": str(UUID(file_id)),
        "version": version,
        "exp": current_time + expires_in,
    }

    payload = _encode(
        json.dumps(
            claims,
            separators=(",", ":"),
            sort_keys=True
        ).encode("utf-8")
    )

    signature = _signature(
        payload,
        settings
    )

    return f"{payload}.{signature}"


def verify_share_token(
    token: str,
    tenant_id: str,
    settings: Settings,
    *,
    now: int | None = None
) -> ShareClaims:

    try:

        if len(token) > 2048:
            raise ValueError("Token too long")

        payload, signature = token.split(".")

        supplied_signature = _decode(signature)

        expected_signature = _decode(
            _signature(payload, settings)
        )

        if not hmac.compare_digest(
            supplied_signature,
            expected_signature
        ):

            raise ValueError("Invalid signature")

        data = json.loads(
            _decode(payload).decode("utf-8")
        )

        required = {
            "link_id",
            "tenant_id",
            "file_id",
            "version",
            "exp"
        }

        if not isinstance(data, dict):
            raise ValueError("Invalid payload")

        if set(data) != required:
            raise ValueError("Invalid claims")

        if (
            type(data["version"]) is not int
            or data["version"] < 1
            or type(data["exp"]) is not int
            or data["exp"] < 0
        ):

            raise ValueError("Invalid claim values")

        claims = ShareClaims(
            link_id=str(UUID(data["link_id"])),
            tenant_id=str(UUID(data["tenant_id"])),
            file_id=str(UUID(data["file_id"])),
            version=data["version"],
            expires_at=data["exp"]
        )

        expected_tenant = str(UUID(tenant_id))

    except (
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        UnicodeError,
        binascii.Error
    ):

        raise share_not_found() from None

    if claims.tenant_id != expected_tenant:
        raise share_not_found()

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    if current_time >= claims.expires_at:
        raise share_gone()

    return claims