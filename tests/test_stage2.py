from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from campusdrive.config import Settings
from campusdrive.main import create_app
from campusdrive.models import Tenant
from campusdrive import share_tokens


PASSWORD = "test-password-123"


@pytest.fixture
def setup(tmp_path: Path):

    settings = Settings(
        jwt_secret="test-only-secret-not-for-production-123456789",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "objects"
    )

    with TestClient(create_app(settings)) as client:
        yield client, settings


def register(client, slug):

    response = client.post(
        "/api/v1/tenants",
        json={
            "slug": slug,
            "name": slug,
            "plan": "free",
            "admin": {
                "email": "admin@example.com",
                "password": PASSWORD
            }
        }
    )

    assert response.status_code == 201, response.text

    return response.json()


def login(client, slug):

    response = client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": slug,
            "email": "admin@example.com",
            "password": PASSWORD
        }
    )

    assert response.status_code == 200, response.text

    return {
        "Authorization":
            f"Bearer {response.json()['access_token']}"
    }


def upload(
    client,
    headers,
    name="report.txt",
    data=b"hello"
):

    return client.post(
        "/api/v1/files",
        headers=headers,
        files={"file": (name, data)}
    )


def create_share(
    client,
    headers,
    file_id,
    version=1,
    expires_in=300
):

    return client.post(
        f"/api/v1/files/{file_id}/versions/{version}/share-links",
        headers=headers,
        json={"expires_in": expires_in}
    )


# Test 1: Complete version lifecycle

def test_version_lifecycle_api(setup):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    first = upload(
        client,
        headers,
        data=b"old"
    )

    assert first.status_code == 201

    file_id = first.json()["id"]

    second = upload(
        client,
        headers,
        data=b"updated"
    )

    assert second.status_code == 201
    assert second.json()["id"] == file_id
    assert second.json()["version"] == 2

    history = client.get(
        f"/api/v1/files/{file_id}/versions",
        headers=headers
    )

    assert history.status_code == 200

    assert [
        item["version"]
        for item in history.json()
    ] == [1, 2]

    old_file = client.get(
        f"/api/v1/files/{file_id}/versions/1/content",
        headers=headers
    )

    assert old_file.content == b"old"

    latest = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=headers
    )

    assert latest.content == b"updated"

    restored = client.post(
        f"/api/v1/files/{file_id}/versions/1/restore",
        headers=headers
    )

    assert restored.status_code == 201
    assert restored.json()["version"] == 3

    latest = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=headers
    )

    assert latest.content == b"old"

    usage = client.get(
        "/api/v1/tenants/me",
        headers=headers
    )

    assert usage.json()["used_bytes"] == 13

    deleted = client.delete(
        f"/api/v1/files/{file_id}",
        headers=headers
    )

    assert deleted.status_code == 204

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 0

    assert client.get(
        f"/api/v1/files/{file_id}/versions",
        headers=headers
    ).status_code == 404


# Test 2: Historical version quota

def test_version_quota_api(setup, monkeypatch):

    client, _ = setup

    monkeypatch.setattr(
        Tenant,
        "quota_bytes",
        property(lambda _: 10)
    )

    register(client, "coding-club")

    headers = login(client, "coding-club")

    first = upload(
        client,
        headers,
        data=b"123456"
    )

    assert first.status_code == 201

    file_id = first.json()["id"]

    rejected = upload(
        client,
        headers,
        data=b"abcdef"
    )

    assert rejected.status_code == 413

    assert (
        rejected.json()["error"]["code"]
        == "quota_exceeded"
    )

    restore = client.post(
        f"/api/v1/files/{file_id}/versions/1/restore",
        headers=headers
    )

    assert restore.status_code == 413

    history = client.get(
        f"/api/v1/files/{file_id}/versions",
        headers=headers
    )

    assert len(history.json()) == 1

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 6


# Test 3: Share exact version and revoke

def test_share_version_and_revoke_api(setup):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    first = upload(
        client,
        headers,
        data=b"old"
    )

    file_id = first.json()["id"]

    upload(
        client,
        headers,
        data=b"new"
    )

    share = create_share(
        client,
        headers,
        file_id,
        version=1
    )

    assert share.status_code == 201

    token = share.json()["token"]

    download = client.get(
        f"/api/v1/share-links/{token}/content",
        headers=headers
    )

    assert download.status_code == 200
    assert download.content == b"old"

    revoked = client.delete(
        f"/api/v1/share-links/{token}",
        headers=headers
    )

    assert revoked.status_code == 204

    download = client.get(
        f"/api/v1/share-links/{token}/content",
        headers=headers
    )

    assert download.status_code == 410

    assert (
        download.json()["error"]["code"]
        == "share_gone"
    )


# Test 4: Expired share link

def test_expired_share_api(setup, monkeypatch):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    file_id = upload(
        client,
        headers
    ).json()["id"]

    response = create_share(
        client,
        headers,
        file_id,
        expires_in=60
    )

    assert response.status_code == 201

    token = response.json()["token"]
    expiry = response.json()["expires_at"]

    monkeypatch.setattr(
        share_tokens,
        "time",
        SimpleNamespace(
            time=lambda: expiry
        )
    )

    response = client.get(
        f"/api/v1/share-links/{token}/content",
        headers=headers
    )

    assert response.status_code == 410


# Test 5: Tampered share link

def test_tampered_share_api(setup):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    file_id = upload(
        client,
        headers
    ).json()["id"]

    share = create_share(
        client,
        headers,
        file_id
    )

    assert share.status_code == 201

    token = share.json()["token"]

    payload, signature = token.split(".")

    tampered = (
        ("A" if payload[0] != "A" else "B")
        + payload[1:]
        + "."
        + signature
    )

    response = client.get(
        f"/api/v1/share-links/{tampered}/content",
        headers=headers
    )

    assert response.status_code == 404


# Test 6: Cross-tenant version and share access

def test_stage2_tenant_isolation_api(setup):

    client, _ = setup

    register(client, "club-alpha")
    register(client, "club-beta")

    alpha = login(client, "club-alpha")
    beta = login(client, "club-beta")

    file_id = upload(
        client,
        beta
    ).json()["id"]

    share = create_share(
        client,
        beta,
        file_id
    )

    assert share.status_code == 201

    token = share.json()["token"]

    endpoints = [
        (
            "GET",
            f"/api/v1/files/{file_id}/versions"
        ),
        (
            "GET",
            f"/api/v1/files/{file_id}/versions/1/content"
        ),
        (
            "POST",
            f"/api/v1/files/{file_id}/versions/1/restore"
        ),
        (
            "POST",
            f"/api/v1/files/{file_id}/versions/1/share-links"
        ),
        (
            "GET",
            f"/api/v1/share-links/{token}/content"
        ),
        (
            "DELETE",
            f"/api/v1/share-links/{token}"
        )
    ]

    for method, endpoint in endpoints:

        options = {"headers": alpha}

        if (
            method == "POST"
            and endpoint.endswith("/share-links")
        ):
            options["json"] = {"expires_in": 300}

        response = client.request(
            method,
            endpoint,
            **options
        )

        assert response.status_code == 404, (
            method,
            endpoint,
            response.text
        )

    assert client.get(
        f"/api/v1/share-links/{token}/content",
        headers=beta
    ).status_code == 200


# Test 7: Missing version and unauthenticated sharing

def test_missing_version_and_share_auth(setup):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    file_id = upload(
        client,
        headers
    ).json()["id"]

    missing = client.get(
        f"/api/v1/files/{file_id}/versions/99/content",
        headers=headers
    )

    assert missing.status_code == 404

    missing_share = create_share(
        client,
        headers,
        file_id,
        version=99
    )

    assert missing_share.status_code == 404

    valid_share = create_share(
        client,
        headers,
        file_id
    )

    assert valid_share.status_code == 201

    token = valid_share.json()["token"]

    response = client.get(
        f"/api/v1/share-links/{token}/content"
    )

    assert response.status_code == 401