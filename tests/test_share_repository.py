from io import BytesIO

import pytest

from campusdrive.config import Settings

from campusdrive.db import (
    create_database,
    initialize_database
)

from campusdrive.errors import APIError

from campusdrive.repository import (
    TenantDirectory,
    TenantRepository
)

from campusdrive.share_repository import ShareRepository

from campusdrive.storage import LocalDiskBackend


@pytest.fixture
def share_repo_setup(tmp_path):

    settings = Settings(
        jwt_secret="test-only-secret-not-for-production-123456789",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "objects"
    )

    engine, sessions = create_database(
        settings.database_url
    )

    initialize_database(engine)

    directory = TenantDirectory(sessions)

    tenant, _ = directory.register(
        "coding-club",
        "Coding Club",
        "free",
        "admin@example.com",
        "unused-test-hash"
    )

    other_tenant, _ = directory.register(
        "other-club",
        "Other Club",
        "free",
        "admin@example.com",
        "unused-test-hash"
    )

    repo = TenantRepository(
        sessions,
        tenant.id
    )

    storage = LocalDiskBackend(
        settings.storage_dir
    )

    share_repo = ShareRepository(
        sessions,
        tenant.id,
        settings
    )

    other_share_repo = ShareRepository(
        sessions,
        other_tenant.id,
        settings
    )

    record = repo.upload_version(
        "report.txt",
        5,
        BytesIO(b"hello"),
        storage
    )

    try:

        yield (
            share_repo,
            other_share_repo,
            record,
            sessions,
            settings
        )

    finally:
        engine.dispose()


def test_create_and_redeem(share_repo_setup):

    share_repo, _, record, _, _ = share_repo_setup

    token, claims = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    file_record, version = share_repo.redeem(
        token,
        now=1100
    )

    assert file_record.id == record.id
    assert version.version == 1
    assert version.size_bytes == 5
    assert claims.expires_at == 1300


def test_revoke_share_link(share_repo_setup):

    share_repo, _, record, _, _ = share_repo_setup

    token, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    share_repo.revoke(
        token,
        now=1001
    )

    with pytest.raises(APIError) as exc:

        share_repo.redeem(
            token,
            now=1002
        )

    assert exc.value.status_code == 410


def test_revocation_is_idempotent(share_repo_setup):

    share_repo, _, record, _, _ = share_repo_setup

    token, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    share_repo.revoke(
        token,
        now=1001
    )

    share_repo.revoke(
        token,
        now=1002
    )

    with pytest.raises(APIError) as exc:

        share_repo.redeem(
            token,
            now=1003
        )

    assert exc.value.status_code == 410


def test_independent_share_links(share_repo_setup):

    share_repo, _, record, _, _ = share_repo_setup

    first, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    second, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    share_repo.revoke(
        first,
        now=1001
    )

    with pytest.raises(APIError) as exc:

        share_repo.redeem(
            first,
            now=1002
        )

    assert exc.value.status_code == 410

    file_record, _ = share_repo.redeem(
        second,
        now=1002
    )

    assert file_record.id == record.id


def test_cross_tenant_share_access(share_repo_setup):

    share_repo, other_share_repo, record, _, _ = (
        share_repo_setup
    )

    token, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    operations = [
        lambda: other_share_repo.create(
            record.id,
            1,
            300,
            now=1001
        ),
        lambda: other_share_repo.redeem(
            token,
            now=1001
        ),
        lambda: other_share_repo.revoke(
            token,
            now=1001
        )
    ]

    for operation in operations:

        with pytest.raises(APIError) as exc:
            operation()

        assert exc.value.status_code == 404

    file_record, _ = share_repo.redeem(
        token,
        now=1002
    )

    assert file_record.id == record.id


def test_revocation_persistence(share_repo_setup):

    share_repo, _, record, sessions, settings = (
        share_repo_setup
    )

    token, _ = share_repo.create(
        record.id,
        1,
        300,
        now=1000
    )

    share_repo.revoke(
        token,
        now=1001
    )

    second_instance = ShareRepository(
        sessions,
        share_repo.tenant_id,
        settings
    )

    with pytest.raises(APIError) as exc:

        second_instance.redeem(
            token,
            now=1002
        )

    assert exc.value.status_code == 410