from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO
from uuid import UUID

import os
import re
import shutil


def object_key(
    tenant_id: str,
    file_id: str,
    version: int
) -> str:

    if version < 1:
        raise ValueError("Version must be positive")

    return f"{UUID(tenant_id)}/{UUID(file_id)}/v{version}"


class StorageBackend(ABC):

    @abstractmethod
    def put(
        self,
        key: str,
        source: BinaryIO
    ) -> None:
        """Create an immutable object."""

    @abstractmethod
    def get(self, key: str) -> BinaryIO:
        """Return a readable binary stream."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete an object if it exists."""


class LocalDiskBackend(StorageBackend):

    def __init__(self, root: Path) -> None:

        self.root = root.resolve()

        self.root.mkdir(
            parents=True,
            exist_ok=True
        )

    def _path(self, key: str) -> Path:

        parts = key.split("/")

        if (
            len(parts) != 3
            or not re.fullmatch(
                r"v[1-9][0-9]*",
                parts[2]
            )
        ):
            raise ValueError("Invalid object key")

        if object_key(
            parts[0],
            parts[1],
            int(parts[2][1:])
        ) != key:
            raise ValueError("Invalid object key")

        path = (self.root / key).resolve()

        if not path.is_relative_to(self.root):
            raise ValueError("Invalid object path")

        return path

    def put(
        self,
        key: str,
        source: BinaryIO
    ) -> None:

        path = self._path(key)

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary: Path | None = None

        try:
            with NamedTemporaryFile(
                dir=path.parent,
                delete=False
            ) as target:

                temporary = Path(target.name)

                shutil.copyfileobj(
                    source,
                    target,
                    length=1024 * 1024
                )

                target.flush()
                os.fsync(target.fileno())

            # Publish without overwriting existing versions.
            os.link(temporary, path)

        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def get(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)