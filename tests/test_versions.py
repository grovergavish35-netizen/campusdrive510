from io import BytesIO

import pytest

from campusdrive.db import (
    create_database,
    initialize_database
)

from campusdrive.errors import APIError
from campusdrive.models import Tenant

from campusdrive.repository import (
    TenantDirectory,
    TenantRepository
)

from campusdrive.storage import (
    LocalDiskBackend,
    object_key
)


@pytest.fixture
def version_setup(tmp_path):

    engine, sessions = create_database(
        f"sqlite:///{tmp_path / 'test.db'}"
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

    repo = TenantRepository(
        sessions,
        tenant.id
    )

    storage = LocalDiskBackend(
        tmp_path / "objects"
    )

    try:
        yield repo, storage, directory, sessions
    finally:
        engine.dispose()


def test_version_creation(version_setup):

    repo, storage, _, _ = version_setup

    first = repo.upload_version(
        "report.txt",
        3,
        BytesIO(b"old"),
        storage
    )

    second = repo.upload_version(
        "report.txt",
        7,
        BytesIO(b"updated"),
        storage
    )

    assert first.id == second.id
    assert first.version == 1
    assert second.version == 2

    versions = repo.list_versions(first.id)

    assert [v.version for v in versions] == [1, 2]

    with storage.get(
        object_key(repo.tenant_id, first.id, 1)
    ) as stream:

        assert stream.read() == b"old"

    assert repo.tenant().used_bytes == 10


def test_version_restore(version_setup):

    repo, storage, _, _ = version_setup

    first = repo.upload_version(
        "report.txt",
        3,
        BytesIO(b"old"),
        storage
    )

    repo.upload_version(
        "report.txt",
        3,
        BytesIO(b"new"),
        storage
    )

    restored = repo.restore_version(
        first.id,
        1,
        storage
    )

    assert restored.version == 3

    with storage.get(
        object_key(repo.tenant_id, first.id, 3)
    ) as stream:

        assert stream.read() == b"old"

    assert len(repo.list_versions(first.id)) == 3
    assert repo.tenant().used_bytes == 9


def test_version_quota(version_setup, monkeypatch):

    repo, storage, _, _ = version_setup

    monkeypatch.setattr(
        Tenant,
        "quota_bytes",
        property(lambda _: 10)
    )

    first = repo.upload_version(
        "test.txt",
        6,
        BytesIO(b"123456"),
        storage
    )

    with pytest.raises(APIError) as exc:

        repo.upload_version(
            "test.txt",
            6,
            BytesIO(b"abcdef"),
            storage
        )

    assert exc.value.status_code == 413

    with pytest.raises(APIError) as exc:

        repo.restore_version(
            first.id,
            1,
            storage
        )

    assert exc.value.status_code == 413
    assert repo.tenant().used_bytes == 6
    assert len(repo.list_versions(first.id)) == 1


def test_version_isolation(version_setup):

    repo, storage, directory, sessions = version_setup

    other_tenant, _ = directory.register(
        "other-club",
        "Other Club",
        "free",
        "admin@example.com",
        "unused-test-hash"
    )

    other_repo = TenantRepository(
        sessions,
        other_tenant.id
    )

    first = repo.upload_version(
        "report.txt",
        5,
        BytesIO(b"hello"),
        storage
    )

    operations = [
        lambda: other_repo.list_versions(first.id),
        lambda: other_repo.get_version(first.id, 1),
        lambda: other_repo.restore_version(
            first.id,
            1,
            storage
        ),
        lambda: other_repo.delete_file(
            first.id,
            storage
        )
    ]

    for operation in operations:

        with pytest.raises(APIError) as exc:
            operation()

        assert exc.value.status_code == 404

    assert repo.tenant().used_bytes == 5


def test_delete_all_versions(version_setup):

    repo, storage, _, _ = version_setup

    first = repo.upload_version(
        "report.txt",
        5,
        BytesIO(b"hello"),
        storage
    )

    repo.upload_version(
        "report.txt",
        5,
        BytesIO(b"world"),
        storage
    )

    assert repo.tenant().used_bytes == 10

    repo.delete_file(
        first.id,
        storage
    )

    assert repo.tenant().used_bytes == 0
    assert repo.list_files() == []

    for version in (1, 2):

        with pytest.raises(FileNotFoundError):

            storage.get(
                object_key(
                    repo.tenant_id,
                    first.id,
                    version
                )
            )