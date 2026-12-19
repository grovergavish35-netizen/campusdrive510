from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from campusdrive.config import Settings
from campusdrive.db import create_database
from campusdrive.main import create_app

from campusdrive.models import (
    Base,
    Tenant,
    User,
    FileRecord,
    LoginLimit
)

from campusdrive.repository import (
    TenantDirectory,
    _Scope,
    write_transaction
)

from campusdrive.security import hash_password

from campusdrive.storage import (
    LocalDiskBackend,
    object_key
)

from campusdrive.errors import APIError

from campusdrive.share_tokens import (
    issue_share_token,
    verify_share_token
)


PASSWORD = "test-password-123"


@pytest.fixture
def settings(tmp_path: Path):

    return Settings(
        jwt_secret="test-only-secret-not-for-production-123456789",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "objects"
    )


def register(client):

    response = client.post(
        "/api/v1/tenants",
        json={
            "slug": "coding-club",
            "name": "Coding Club",
            "plan": "free",
            "admin": {
                "email": "admin@example.com",
                "password": PASSWORD
            }
        }
    )

    assert response.status_code == 201

    return response.json()


def login(client):

    response = client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": "coding-club",
            "email": "admin@example.com",
            "password": PASSWORD
        }
    )

    assert response.status_code == 200

    return {
        "Authorization":
            f"Bearer {response.json()['access_token']}"
    }


def upload(
    client,
    headers,
    content=b"hello",
    filename="report.txt"
):

    response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (filename, content)
        }
    )

    assert response.status_code == 201, response.text

    return response.json()


def create_share(
    client,
    headers,
    file_id
):

    response = client.post(
        f"/api/v1/files/{file_id}/versions/1/share-links",
        headers=headers,
        json={
            "expires_in": 300
        }
    )

    assert response.status_code == 201

    return response.json()["token"]


# Test 1: Stage 1 database migration

def test_legacy_database_migration(settings):

    engine, sessions = create_database(
        settings.database_url
    )

    storage = LocalDiskBackend(
        settings.storage_dir
    )

    content = b"legacy stage one file"

    file_id = str(uuid4())

    try:

        Base.metadata.create_all(
            engine,
            tables=[
                Tenant.__table__,
                User.__table__,
                FileRecord.__table__,
                LoginLimit.__table__
            ]
        )

        directory = TenantDirectory(sessions)

        tenant, _ = directory.register(
            "coding-club",
            "Coding Club",
            "free",
            "admin@example.com",
            hash_password(PASSWORD)
        )

        with write_transaction(sessions) as session:

            scope = _Scope(
                session,
                tenant.id
            )

            tenant_record = scope.tenant()

            session.add(
                FileRecord(
                    tenant_id=tenant.id,
                    id=file_id,
                    filename="legacy.txt",
                    size_bytes=len(content),
                    version=1
                )
            )

            tenant_record.used_bytes = len(content)

        storage.put(
            object_key(
                tenant.id,
                file_id,
                1
            ),
            BytesIO(content)
        )

    finally:
        engine.dispose()

    # Startup must migrate existing Stage 1 data.

    with TestClient(create_app(settings)) as client:

        headers = login(client)

        response = client.get(
            f"/api/v1/files/{file_id}/versions",
            headers=headers
        )

        assert response.status_code == 200

        versions = response.json()

        assert len(versions) == 1
        assert versions[0]["version"] == 1
        assert versions[0]["size_bytes"] == len(content)

        downloaded = client.get(
            f"/api/v1/files/{file_id}/versions/1/content",
            headers=headers
        )

        assert downloaded.content == content

        quota = client.get(
            "/api/v1/tenants/me",
            headers=headers
        )

        assert quota.json()["used_bytes"] == len(content)

    # Repeated migration must not duplicate versions.

    with TestClient(create_app(settings)) as client:

        versions = client.get(
            f"/api/v1/files/{file_id}/versions",
            headers=headers
        ).json()

        assert len(versions) == 1

        assert client.get(
            "/api/v1/tenants/me",
            headers=headers
        ).json()["used_bytes"] == len(content)


# Test 2: Revocation across application instances

def test_revocation_across_instances(settings):

    with TestClient(create_app(settings)) as first:

        register(first)

        headers = login(first)

        file = upload(
            first,
            headers
        )

        token = create_share(
            first,
            headers,
            file["id"]
        )

        with TestClient(create_app(settings)) as second:

            response = second.get(
                f"/api/v1/share-links/{token}/content",
                headers=headers
            )

            assert response.status_code == 200

            revoked = second.delete(
                f"/api/v1/share-links/{token}",
                headers=headers
            )

            assert revoked.status_code == 204

            response = first.get(
                f"/api/v1/share-links/{token}/content",
                headers=headers
            )

            assert response.status_code == 410

    # Revocation must survive application restart.

    with TestClient(create_app(settings)) as restarted:

        response = restarted.get(
            f"/api/v1/share-links/{token}/content",
            headers=headers
        )

        assert response.status_code == 410


# Test 3: Reject share token after secret rotation

def test_secret_rotation(settings):

    tenant_id = str(uuid4())
    file_id = str(uuid4())

    token = issue_share_token(
        tenant_id=tenant_id,
        file_id=file_id,
        version=1,
        expires_in=300,
        settings=settings,
        now=1000
    )

    rotated_settings = Settings(
        jwt_secret="rotated-test-secret-not-for-production-987654321"
    )

    with pytest.raises(APIError) as exc:

        verify_share_token(
            token,
            tenant_id,
            rotated_settings,
            now=1001
        )

    assert exc.value.status_code == 404


# Test 4: Share link after file deletion

def test_deleted_file_share_link(settings):

    with TestClient(create_app(settings)) as client:

        register(client)

        headers = login(client)

        file = upload(
            client,
            headers
        )

        token = create_share(
            client,
            headers,
            file["id"]
        )

        deleted = client.delete(
            f"/api/v1/files/{file['id']}",
            headers=headers
        )

        assert deleted.status_code == 204

        response = client.get(
            f"/api/v1/share-links/{token}/content",
            headers=headers
        )

        assert response.status_code == 404

        assert client.get(
            "/api/v1/tenants/me",
            headers=headers
        ).json()["used_bytes"] == 0


# Test 5: Concurrent uploads of the same filename

def test_concurrent_file_versions(settings):

    with TestClient(create_app(settings)) as client:

        register(client)

        headers = login(client)

        def upload_same_file(index):

            return upload(
                client,
                headers,
                content=f"version-{index}".encode(),
                filename="shared.txt"
            )

        with ThreadPoolExecutor(max_workers=3) as executor:

            results = list(
                executor.map(
                    upload_same_file,
                    (1, 2, 3)
                )
            )

        file_ids = {
            result["id"]
            for result in results
        }

        assert len(file_ids) == 1

        assert sorted(
            result["version"]
            for result in results
        ) == [1, 2, 3]

        file_id = results[0]["id"]

        history = client.get(
            f"/api/v1/files/{file_id}/versions",
            headers=headers
        ).json()

        assert len(history) == 3

        downloaded = set()

        for version in (1, 2, 3):

            response = client.get(
                f"/api/v1/files/{file_id}/versions/{version}/content",
                headers=headers
            )

            assert response.status_code == 200

            downloaded.add(response.content)

        assert downloaded == {
            b"version-1",
            b"version-2",
            b"version-3"
        }

        assert client.get(
            "/api/v1/tenants/me",
            headers=headers
        ).json()["used_bytes"] == 27


# Test 6: Invalid share expiration

def test_invalid_share_expiration(settings):

    with TestClient(create_app(settings)) as client:

        register(client)

        headers = login(client)

        file = upload(
            client,
            headers
        )

        for value in (
            0,
            -1,
            604801,
            "300",
            True
        ):

            response = client.post(
                f"/api/v1/files/{file['id']}/versions/1/share-links",
                headers=headers,
                json={
                    "expires_in": value
                }
            )

            assert response.status_code == 422