from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from campusdrive.config import Settings
from campusdrive.main import create_app
from campusdrive import share_tokens


PASSWORD = "test-password-123"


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


def login(
    client,
    slug,
    email="admin@example.com"
):

    response = client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": slug,
            "email": email,
            "password": PASSWORD
        }
    )

    assert response.status_code == 200

    return {
        "Authorization":
            f"Bearer {response.json()['access_token']}"
    }


@pytest.fixture
def security_setup(tmp_path: Path):

    settings = Settings(
        jwt_secret="test-only-secret-not-for-production-123456789",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "objects"
    )

    with TestClient(create_app(settings)) as client:

        tenant_a = register(client, "club-alpha")
        tenant_b = register(client, "club-beta")

        alpha = login(client, "club-alpha")
        beta = login(client, "club-beta")

        response = client.post(
            "/api/v1/users",
            headers=alpha,
            json={
                "email": "member@example.com",
                "password": PASSWORD,
                "role": "member"
            }
        )

        assert response.status_code == 201

        alpha_member = login(
            client,
            "club-alpha",
            "member@example.com"
        )

        first = client.post(
            "/api/v1/files",
            headers=beta,
            files={
                "file": (
                    "confidential.txt",
                    b"version-one"
                )
            }
        )

        assert first.status_code == 201

        file_id = first.json()["id"]

        second = client.post(
            "/api/v1/files",
            headers=beta,
            files={
                "file": (
                    "confidential.txt",
                    b"version-two"
                )
            }
        )

        assert second.status_code == 201
        assert second.json()["version"] == 2
        assert second.json()["id"] == file_id

        share = client.post(
            f"/api/v1/files/{file_id}/versions/1/share-links",
            headers=beta,
            json={
                "expires_in": 300
            }
        )

        assert share.status_code == 201

        yield {
            "client": client,
            "settings": settings,
            "alpha": alpha,
            "beta": beta,
            "alpha_member": alpha_member,
            "tenant_a": tenant_a,
            "tenant_b": tenant_b,
            "file_id": file_id,
            "token": share.json()["token"],
            "expires_at": share.json()["expires_at"]
        }


@pytest.mark.parametrize(
    "role",
    ["alpha", "alpha_member"]
)
@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("GET", "/files/{file_id}"),

        ("GET", "/files/{file_id}/content"),

        ("DELETE", "/files/{file_id}"),

        ("GET", "/files/{file_id}/versions"),

        (
            "GET",
            "/files/{file_id}/versions/1/content"
        ),

        (
            "POST",
            "/files/{file_id}/versions/1/restore"
        ),

        (
            "POST",
            "/files/{file_id}/versions/1/share-links"
        ),

        (
            "GET",
            "/share-links/{token}/content"
        ),

        (
            "DELETE",
            "/share-links/{token}"
        )
    ]
)
def test_cross_tenant_endpoint_matrix(
    security_setup,
    role,
    method,
    endpoint
):

    data = security_setup

    client = data["client"]

    path = "/api/v1" + endpoint.format(
        file_id=data["file_id"],
        token=data["token"]
    )

    options = {
        "headers": data[role]
    }

    if (
        method == "POST"
        and path.endswith("/share-links")
    ):

        options["json"] = {
            "expires_in": 300
        }

    response = client.request(
        method,
        path,
        **options
    )

    assert response.status_code == 404, (
        role,
        method,
        endpoint,
        response.text
    )

    owner_file = client.get(
        f"/api/v1/files/{data['file_id']}",
        headers=data["beta"]
    )

    assert owner_file.status_code == 200
    assert owner_file.json()["version"] == 2

    owner_share = client.get(
        f"/api/v1/share-links/{data['token']}/content",
        headers=data["beta"]
    )

    assert owner_share.status_code == 200
    assert owner_share.content == b"version-one"


def test_same_filename_tenant_isolation(
    security_setup
):

    data = security_setup

    client = data["client"]

    assert client.get(
        "/api/v1/files",
        headers=data["alpha"]
    ).json() == []

    response = client.post(
        "/api/v1/files",
        headers=data["alpha"],
        files={
            "file": (
                "confidential.txt",
                b"independent-file"
            )
        }
    )

    assert response.status_code == 201
    assert response.json()["version"] == 1

    assert (
        response.json()["id"]
        != data["file_id"]
    )

    files_a = client.get(
        "/api/v1/files",
        headers=data["alpha"]
    ).json()

    files_b = client.get(
        "/api/v1/files",
        headers=data["beta"]
    ).json()

    assert len(files_a) == 1
    assert len(files_b) == 1

    assert files_a[0]["id"] != files_b[0]["id"]

    assert files_a[0]["version"] == 1
    assert files_b[0]["version"] == 2

    usage_a = client.get(
        "/api/v1/tenants/me",
        headers=data["alpha"]
    ).json()["used_bytes"]

    usage_b = client.get(
        "/api/v1/tenants/me",
        headers=data["beta"]
    ).json()["used_bytes"]

    assert usage_a == len(b"independent-file")

    assert usage_b == (
        len(b"version-one")
        + len(b"version-two")
    )


def test_foreign_revoked_link_returns_404(
    security_setup
):

    data = security_setup

    client = data["client"]

    token = data["token"]

    revoked = client.delete(
        f"/api/v1/share-links/{token}",
        headers=data["beta"]
    )

    assert revoked.status_code == 204

    owner = client.get(
        f"/api/v1/share-links/{token}/content",
        headers=data["beta"]
    )

    assert owner.status_code == 410

    foreign = client.get(
        f"/api/v1/share-links/{token}/content",
        headers=data["alpha"]
    )

    assert foreign.status_code == 404


def test_foreign_expired_link_returns_404(
    security_setup,
    monkeypatch
):

    data = security_setup

    client = data["client"]

    token = data["token"]

    monkeypatch.setattr(
        share_tokens,
        "time",
        SimpleNamespace(
            time=lambda: data["expires_at"]
        )
    )

    assert client.get(
        f"/api/v1/share-links/{token}/content",
        headers=data["beta"]
    ).status_code == 410

    assert client.get(
        f"/api/v1/share-links/{token}/content",
        headers=data["alpha"]
    ).status_code == 404

    assert client.delete(
        f"/api/v1/share-links/{token}",
        headers=data["alpha"]
    ).status_code == 404