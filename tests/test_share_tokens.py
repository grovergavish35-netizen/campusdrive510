from uuid import uuid4

import pytest

from campusdrive.config import Settings
from campusdrive.errors import APIError

from campusdrive.share_tokens import (
    issue_share_token,
    verify_share_token,
    MAX_SHARE_TTL_SECONDS
)


@pytest.fixture
def share_setup():

    settings = Settings(
        jwt_secret="test-only-secret-not-for-production-123456789"
    )

    tenant_id = str(uuid4())
    file_id = str(uuid4())

    return settings, tenant_id, file_id


def test_valid_share_token(share_setup):

    settings, tenant_id, file_id = share_setup

    token = issue_share_token(
        tenant_id,
        file_id,
        2,
        300,
        settings,
        now=1000
    )

    claims = verify_share_token(
        token,
        tenant_id,
        settings,
        now=1100
    )

    assert claims.tenant_id == tenant_id
    assert claims.file_id == file_id
    assert claims.version == 2
    assert claims.expires_at == 1300


def test_expired_share_token(share_setup):

    settings, tenant_id, file_id = share_setup

    token = issue_share_token(
        tenant_id,
        file_id,
        1,
        60,
        settings,
        now=1000
    )

    with pytest.raises(APIError) as exc:

        verify_share_token(
            token,
            tenant_id,
            settings,
            now=1060
        )

    assert exc.value.status_code == 410


def test_tampered_share_token(share_setup):

    settings, tenant_id, file_id = share_setup

    token = issue_share_token(
        tenant_id,
        file_id,
        1,
        300,
        settings,
        now=1000
    )

    payload, signature = token.split(".")

    tampered = (
        ("A" if payload[0] != "A" else "B")
        + payload[1:]
        + "."
        + signature
    )

    with pytest.raises(APIError) as exc:

        verify_share_token(
            tampered,
            tenant_id,
            settings,
            now=1001
        )

    assert exc.value.status_code == 404


def test_cross_tenant_share_token(share_setup):

    settings, tenant_id, file_id = share_setup

    token = issue_share_token(
        tenant_id,
        file_id,
        1,
        300,
        settings,
        now=1000
    )

    other_tenant = str(uuid4())

    with pytest.raises(APIError) as exc:

        verify_share_token(
            token,
            other_tenant,
            settings,
            now=1001
        )

    assert exc.value.status_code == 404


def test_unique_share_links(share_setup):

    settings, tenant_id, file_id = share_setup

    first = issue_share_token(
        tenant_id,
        file_id,
        1,
        300,
        settings,
        now=1000
    )

    second = issue_share_token(
        tenant_id,
        file_id,
        1,
        300,
        settings,
        now=1000
    )

    claims1 = verify_share_token(
        first,
        tenant_id,
        settings,
        now=1000
    )

    claims2 = verify_share_token(
        second,
        tenant_id,
        settings,
        now=1000
    )

    assert first != second
    assert claims1.link_id != claims2.link_id


def test_invalid_expiry(share_setup):

    settings, tenant_id, file_id = share_setup

    for ttl in (0, -1, MAX_SHARE_TTL_SECONDS + 1):

        with pytest.raises(ValueError):

            issue_share_token(
                tenant_id,
                file_id,
                1,
                ttl,
                settings
            )