from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO, TypeVar
from uuid import uuid4

import logging
import time

from sqlalchemy import Select, select, text
from sqlalchemy.orm import Session

from .db import SessionFactory
from .errors import APIError, file_not_found

from .models import (
    FileRecord,
    FileVersion,
    LoginLimit,
    RevokedLink,
    Role,
    Tenant,
    User
)

from .storage import StorageBackend, object_key


Owned = TypeVar(
    "Owned",
    User,
    FileRecord,
    FileVersion,
    LoginLimit,
    RevokedLink
)


@contextmanager
def write_transaction(
    sessions: SessionFactory
) -> Iterator[Session]:

    with sessions() as session, session.begin():

        session.execute(text("BEGIN IMMEDIATE"))

        yield session


class _Scope:

    def __init__(
        self,
        session: Session,
        tenant_id: str
    ) -> None:

        self.session = session
        self.tenant_id = tenant_id

    def select(
        self,
        model: type[Owned]
    ) -> Select[tuple[Owned]]:

        return select(model).where(
            model.tenant_id == self.tenant_id
        )

    def tenant(self) -> Tenant:

        result = self.session.scalar(
            select(Tenant).where(
                Tenant.id == self.tenant_id
            )
        )

        if result is None:
            raise APIError(
                404,
                "tenant_not_found",
                "Tenant not found"
            )

        return result

    def file(self, file_id: str) -> FileRecord:

        result = self.session.scalar(
            self.select(FileRecord).where(
                FileRecord.id == file_id
            )
        )

        if result is None:
            raise file_not_found()

        return result

    def version(
        self,
        file_id: str,
        version: int
    ) -> FileVersion:

        self.file(file_id)

        result = self.session.scalar(
            self.select(FileVersion).where(
                FileVersion.file_id == file_id,
                FileVersion.version == version
            )
        )

        if result is None:
            raise APIError(
                404,
                "version_not_found",
                "File version not found"
            )

        return result

    def versions(
        self,
        file_id: str
    ) -> list[FileVersion]:

        self.file(file_id)

        return list(
            self.session.scalars(
                self.select(FileVersion)
                .where(FileVersion.file_id == file_id)
                .order_by(FileVersion.version)
            )
        )

    def add_user(
        self,
        email: str,
        password_hash: str,
        role: Role
    ) -> User:

        existing = self.session.scalar(
            self.select(User).where(
                User.email == email
            )
        )

        if existing is not None:
            raise APIError(
                409,
                "email_exists",
                "Email already registered in this tenant"
            )

        user = User(
            tenant_id=self.tenant_id,
            id=str(uuid4()),
            email=email,
            password_hash=password_hash,
            role=role.value
        )

        self.session.add(user)

        return user


def backfill_versions(
    sessions: SessionFactory
) -> None:

    with write_transaction(sessions) as session:

        tenant_ids = list(
            session.scalars(select(Tenant.id))
        )

        for tenant_id in tenant_ids:

            scope = _Scope(session, tenant_id)

            records = list(
                session.scalars(
                    scope.select(FileRecord)
                )
            )

            for record in records:

                existing = session.scalar(
                    scope.select(FileVersion).where(
                        FileVersion.file_id == record.id,
                        FileVersion.version == record.version
                    )
                )

                if existing is not None:
                    continue

                if record.version != 1:
                    raise RuntimeError(
                        "Missing version history for existing file"
                    )

                session.add(
                    FileVersion(
                        tenant_id=tenant_id,
                        file_id=record.id,
                        version=1,
                        size_bytes=record.size_bytes,
                        created_at=0
                    )
                )


class TenantDirectory:

    def __init__(
        self,
        sessions: SessionFactory
    ) -> None:

        self.sessions = sessions

    def register(
        self,
        slug: str,
        name: str,
        plan: str,
        email: str,
        password_hash: str
    ) -> tuple[Tenant, User]:

        with write_transaction(self.sessions) as session:

            existing = session.scalar(
                select(Tenant).where(
                    Tenant.slug == slug
                )
            )

            if existing is not None:
                raise APIError(
                    409,
                    "slug_exists",
                    "Tenant slug already exists"
                )

            tenant = Tenant(
                id=str(uuid4()),
                slug=slug,
                name=name,
                plan=plan,
                used_bytes=0
            )

            session.add(tenant)
            session.flush()

            user = _Scope(
                session,
                tenant.id
            ).add_user(
                email,
                password_hash,
                Role.ADMIN
            )

            return tenant, user

    def find_id(
        self,
        slug: str
    ) -> str | None:

        with self.sessions() as session:

            return session.scalar(
                select(Tenant.id).where(
                    Tenant.slug == slug
                )
            )


class TenantRepository:

    def __init__(
        self,
        sessions: SessionFactory,
        tenant_id: str
    ) -> None:

        self.sessions = sessions
        self.tenant_id = tenant_id

    def tenant(self) -> Tenant:

        with self.sessions() as session:

            return _Scope(
                session,
                self.tenant_id
            ).tenant()

    def create_user(
        self,
        email: str,
        password_hash: str,
        role: Role
    ) -> User:

        with write_transaction(self.sessions) as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            scope.tenant()

            return scope.add_user(
                email,
                password_hash,
                role
            )

    def login_user(
        self,
        email: str,
        limit: int,
        window_seconds: int
    ) -> User | None:

        with write_transaction(self.sessions) as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            now = int(time.time())

            window = now - now % window_seconds

            counter = session.scalar(
                scope.select(LoginLimit)
            )

            if counter is None:

                session.add(
                    LoginLimit(
                        tenant_id=self.tenant_id,
                        window_start=window,
                        attempts=1
                    )
                )

            elif counter.window_start != window:

                counter.window_start = window
                counter.attempts = 1

            elif counter.attempts >= limit:

                raise APIError(
                    429,
                    "rate_limited",
                    "Too many login attempts",
                    headers={
                        "Retry-After": str(
                            window + window_seconds - now
                        )
                    }
                )

            else:
                counter.attempts += 1

            return session.scalar(
                scope.select(User).where(
                    User.email == email
                )
            )

    def list_files(self) -> list[FileRecord]:

        with self.sessions() as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            return list(
                session.scalars(
                    scope.select(FileRecord).order_by(
                        FileRecord.filename
                    )
                )
            )

    def get_file(
        self,
        file_id: str
    ) -> FileRecord:

        with self.sessions() as session:

            return _Scope(
                session,
                self.tenant_id
            ).file(file_id)

    def list_versions(
        self,
        file_id: str
    ) -> list[FileVersion]:

        with self.sessions() as session:

            return _Scope(
                session,
                self.tenant_id
            ).versions(file_id)

    def get_version(
        self,
        file_id: str,
        version: int
    ) -> FileVersion:

        with self.sessions() as session:

            return _Scope(
                session,
                self.tenant_id
            ).version(file_id, version)

    def create_file(
        self,
        filename: str,
        size_bytes: int,
        source: BinaryIO,
        storage: StorageBackend
    ) -> FileRecord:

        # Preserve Stage 1 behavior until API integration.
        return self._upload(
            filename,
            size_bytes,
            source,
            storage,
            allow_version=False
        )

    def upload_version(
        self,
        filename: str,
        size_bytes: int,
        source: BinaryIO,
        storage: StorageBackend
    ) -> FileRecord:

        return self._upload(
            filename,
            size_bytes,
            source,
            storage,
            allow_version=True
        )

    def _upload(
        self,
        filename: str,
        size_bytes: int,
        source: BinaryIO,
        storage: StorageBackend,
        *,
        allow_version: bool
    ) -> FileRecord:

        stored_key: str | None = None

        try:

            with write_transaction(self.sessions) as session:

                scope = _Scope(
                    session,
                    self.tenant_id
                )

                tenant = scope.tenant()

                record = session.scalar(
                    scope.select(FileRecord).where(
                        FileRecord.filename == filename
                    )
                )

                if record is not None and not allow_version:
                    raise APIError(
                        409,
                        "filename_exists",
                        "Filename already exists"
                    )

                self._check_quota(
                    tenant,
                    size_bytes
                )

                if record is None:

                    record = FileRecord(
                        tenant_id=self.tenant_id,
                        id=str(uuid4()),
                        filename=filename,
                        size_bytes=size_bytes,
                        version=1
                    )

                    session.add(record)
                    session.flush()

                else:

                    scope.version(
                        record.id,
                        record.version
                    )

                    record.version += 1
                    record.size_bytes = size_bytes

                key = object_key(
                    self.tenant_id,
                    record.id,
                    record.version
                )

                storage.put(key, source)

                stored_key = key

                session.add(
                    FileVersion(
                        tenant_id=self.tenant_id,
                        file_id=record.id,
                        version=record.version,
                        size_bytes=size_bytes,
                        created_at=int(time.time())
                    )
                )

                tenant.used_bytes += size_bytes

            return record

        except Exception:

            if stored_key is not None:
                self._cleanup(storage, stored_key)

            raise

    def restore_version(
        self,
        file_id: str,
        version: int,
        storage: StorageBackend
    ) -> FileRecord:

        stored_key: str | None = None

        try:

            with write_transaction(self.sessions) as session:

                scope = _Scope(
                    session,
                    self.tenant_id
                )

                record = scope.file(file_id)

                old_version = scope.version(
                    file_id,
                    version
                )

                tenant = scope.tenant()

                self._check_quota(
                    tenant,
                    old_version.size_bytes
                )

                old_key = object_key(
                    self.tenant_id,
                    file_id,
                    version
                )

                new_version = record.version + 1

                new_key = object_key(
                    self.tenant_id,
                    file_id,
                    new_version
                )

                with storage.get(old_key) as source:
                    storage.put(new_key, source)

                    stored_key = new_key

                record.version = new_version
                record.size_bytes = old_version.size_bytes

                session.add(
                    FileVersion(
                        tenant_id=self.tenant_id,
                        file_id=file_id,
                        version=new_version,
                        size_bytes=old_version.size_bytes,
                        created_at=int(time.time())
                    )
                )

                tenant.used_bytes += old_version.size_bytes

            return record

        except Exception:

            if stored_key is not None:
                self._cleanup(storage, stored_key)

            raise

    def delete_file(
        self,
        file_id: str,
        storage: StorageBackend
    ) -> None:

        with write_transaction(self.sessions) as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            record = scope.file(file_id)

            tenant = scope.tenant()

            versions = scope.versions(file_id)

            scope.version(file_id, record.version)

            keys = [
                object_key(
                    self.tenant_id,
                    file_id,
                    item.version
                )
                for item in versions
            ]

            total_size = sum(
                item.size_bytes
                for item in versions
            )

            tenant.used_bytes -= total_size

            # Foreign-key cascade deletes version metadata.
            session.delete(record)

        for key in keys:
            self._cleanup(storage, key)

    @staticmethod
    def _check_quota(
        tenant: Tenant,
        size_bytes: int
    ) -> None:

        if size_bytes < 0:
            raise ValueError("Invalid file size")

        if (
            tenant.used_bytes + size_bytes
            > tenant.quota_bytes
        ):
            raise APIError(
                413,
                "quota_exceeded",
                "Upload exceeds tenant storage quota"
            )

    @staticmethod
    def _cleanup(
        storage: StorageBackend,
        key: str
    ) -> None:

        try:
            storage.delete(key)

        except OSError:
            logging.getLogger(__name__).exception(
                "Could not clean up storage object"
            )