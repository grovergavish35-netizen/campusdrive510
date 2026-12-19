from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from campusdrive.config import Settings
from campusdrive.main import create_app
from campusdrive.models import Plan, Tenant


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


def register(
    client: TestClient,
    slug: str,
    plan: str = "free"
):

    response = client.post(
        "/api/v1/tenants",
        json={
            "slug": slug,
            "name": slug,
            "plan": plan,
            "admin": {
                "email": "admin@example.com",
                "password": PASSWORD
            }
        }
    )

    assert response.status_code == 201, response.text

    return response.json()


def login(
    client: TestClient,
    slug: str,
    email: str = "admin@example.com"
):

    response = client.post(
        "/api/v1/auth/token",
        json={
            "tenant_slug": slug,
            "email": email,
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
    name="test.txt",
    data=b"hello"
):

    return client.post(
        "/api/v1/files",
        headers=headers,
        files={"file": (name, data)}
    )


# Test 1: Complete file lifecycle

def test_file_lifecycle(setup):

    client, settings = setup

    tenant = register(
        client,
        "coding-club"
    )["tenant"]

    headers = login(client, "coding-club")

    response = upload(client, headers)

    assert response.status_code == 201

    file = response.json()

    assert file["tenant_id"] == tenant["id"]
    assert file["version"] == 1
    assert file["size_bytes"] == 5

    path = (
        settings.storage_dir
        / tenant["id"]
        / file["id"]
        / "v1"
    )

    assert path.read_bytes() == b"hello"

    assert client.get(
        "/api/v1/files",
        headers=headers
    ).json() == [file]

    assert client.get(
        f"/api/v1/files/{file['id']}",
        headers=headers
    ).json() == file

    assert client.get(
        f"/api/v1/files/{file['id']}/content",
        headers=headers
    ).content == b"hello"

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 5

    response = client.delete(
        f"/api/v1/files/{file['id']}",
        headers=headers
    )

    assert response.status_code == 204
    assert response.content == b""
    assert not path.exists()

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 0


# Test 2: Tenant isolation

def test_tenant_isolation(setup):

    client, _ = setup

    register(client, "club-alpha")
    register(client, "club-beta")

    alpha = login(client, "club-alpha")
    beta = login(client, "club-beta")

    foreign = upload(client, beta).json()

    assert client.get(
        "/api/v1/files",
        headers=alpha
    ).json() == []

    for method, suffix in [
        ("GET", ""),
        ("GET", "/content"),
        ("DELETE", "")
    ]:

        response = client.request(
            method,
            f"/api/v1/files/{foreign['id']}{suffix}",
            headers=alpha
        )

        assert response.status_code == 404

        assert (
            response.json()["error"]["code"]
            == "file_not_found"
        )

    assert upload(
        client,
        alpha
    ).status_code == 201

    assert client.get(
        f"/api/v1/files/{foreign['id']}/content",
        headers=beta
    ).content == b"hello"


# Test 3: Role-based access control

def test_member_permissions(setup):

    client, _ = setup

    register(client, "coding-club")

    admin = login(client, "coding-club")

    data = {
        "email": "member@example.com",
        "password": PASSWORD
    }

    assert client.post(
        "/api/v1/users",
        headers=admin,
        json=data
    ).status_code == 201

    member = login(
        client,
        "coding-club",
        data["email"]
    )

    assert client.post(
        "/api/v1/users",
        headers=member,
        json=data
    ).status_code == 403

    assert upload(
        client,
        member
    ).status_code == 201


# Test 4: Duplicate filename creates a new version

def test_duplicate_filename_creates_version(setup):

    client, _ = setup

    register(client, "coding-club")

    headers = login(client, "coding-club")

    first = upload(client, headers)

    assert first.status_code == 201
    assert first.json()["version"] == 1

    second = upload(client, headers)

    assert second.status_code == 201
    assert second.json()["version"] == 2

    assert first.json()["id"] == second.json()["id"]

    assert upload(
        client,
        headers,
        "../escape.txt"
    ).status_code == 422

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 10


# Test 5: Missing and tampered JWT

def test_auth_required_and_tampered_token(setup):

    client, _ = setup

    assert client.get(
        "/api/v1/files"
    ).status_code == 401

    register(client, "coding-club")

    auth = login(client, "coding-club")

    token = auth["Authorization"].split(" ")[1]

    pieces = token.split(".")

    pieces[2] = (
        "A" if pieces[2][0] != "A" else "B"
    ) + pieces[2][1:]

    response = client.get(
        "/api/v1/files",
        headers={
            "Authorization": "Bearer " + ".".join(pieces)
        }
    )

    assert response.status_code == 401


# Test 6: Free and pro plan quotas

def test_plan_quotas(setup):

    client, _ = setup

    free = register(
        client,
        "free-club"
    )["tenant"]

    pro = register(
        client,
        "pro-club",
        "pro"
    )["tenant"]

    assert (
        free["quota_bytes"]
        == 100_000_000
        == Plan.FREE.quota_bytes
    )

    assert (
        pro["quota_bytes"]
        == 1_000_000_000
        == Plan.PRO.quota_bytes
    )


# Test 7: Concurrent quota enforcement

def test_quota_and_concurrent_uploads(setup, monkeypatch):

    client, settings = setup

    monkeypatch.setattr(
        Tenant,
        "quota_bytes",
        property(lambda _: 10)
    )

    tenant = register(
        client,
        "coding-club"
    )["tenant"]

    headers = login(client, "coding-club")

    with ThreadPoolExecutor(max_workers=2) as executor:

        results = list(
            executor.map(
                lambda i: upload(
                    client,
                    headers,
                    f"{i}.txt",
                    b"123456"
                ),
                (1, 2)
            )
        )

    assert sorted(
        r.status_code for r in results
    ) == [201, 413]

    assert client.get(
        "/api/v1/tenants/me",
        headers=headers
    ).json()["used_bytes"] == 6

    assert len(
        list(
            (settings.storage_dir / tenant["id"])
            .glob("*/v1")
        )
    ) == 1

    assert upload(
        client,
        headers,
        "exact.txt",
        b"1234"
    ).status_code == 201

    assert upload(
        client,
        headers,
        "over.txt",
        b"x"
    ).status_code == 413


# Test 8: Persistent login rate limiting

def test_login_limit(tmp_path):

    settings = Settings(
        jwt_secret="test-only-secret-not-for-production-123456789",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "objects",
        login_limit=2,
        login_window_seconds=3600
    )

    with TestClient(create_app(settings)) as client:

        register(client, "coding-club")

        login(client, "coding-club")
        login(client, "coding-club")

        response = client.post(
            "/api/v1/auth/token",
            json={
                "tenant_slug": "coding-club",
                "email": "admin@example.com",
                "password": PASSWORD
            }
        )

        assert response.status_code == 429

        assert int(
            response.headers["Retry-After"]
        ) > 0


# Test 9: Stateless cross-instance persistence

def test_persistence_and_cross_instance(setup):

    client, settings = setup

    register(client, "coding-club")

    auth = login(client, "coding-club")

    record = upload(client, auth).json()

    with TestClient(create_app(settings)) as second:

        assert second.get(
            "/api/v1/files",
            headers=auth
        ).json() == [record]

        assert second.get(
            f"/api/v1/files/{record['id']}/content",
            headers=auth
        ).content == b"hello"