from io import BytesIO
from uuid import uuid4

import pytest

from campusdrive.storage import (
    LocalDiskBackend,
    object_key
)


def test_storage_lifecycle(tmp_path):

    storage = LocalDiskBackend(tmp_path)

    key = object_key(
        str(uuid4()),
        str(uuid4()),
        1
    )

    content = b"CampusDrive test file"

    storage.put(key, BytesIO(content))

    with storage.get(key) as file:
        assert file.read() == content

    storage.delete(key)

    assert not (tmp_path / key).exists()


def test_prevent_overwriting(tmp_path):

    storage = LocalDiskBackend(tmp_path)

    key = object_key(
        str(uuid4()),
        str(uuid4()),
        1
    )

    storage.put(key, BytesIO(b"Original file"))

    with pytest.raises(FileExistsError):
        storage.put(key, BytesIO(b"Modified file"))

    with storage.get(key) as file:
        assert file.read() == b"Original file"


def test_invalid_object_key(tmp_path):

    storage = LocalDiskBackend(tmp_path)

    with pytest.raises(ValueError):
        storage.get("../../secret.txt")


def test_invalid_version():

    with pytest.raises(ValueError):
        object_key(
            str(uuid4()),
            str(uuid4()),
            0
        )