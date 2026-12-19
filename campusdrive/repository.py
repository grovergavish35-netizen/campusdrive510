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
    LoginLimit,
    Role,
    Tenant,
    User
)

from .storage import StorageBackend, object_key


Owned = TypeVar(
    "Owned",
    User,
    FileRecord,
    LoginLimit
)


@contextmanager
def write_transaction(
    sessions: SessionFactory
) -> Iterator[Session]:

    with sessions() as session, session.begin():

        # Prevent concurrent writes from bypassing quota checks.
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

    def find_id(self, slug: str) -> str | None:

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

    def get_file(self, file_id: str) -> FileRecord:

        with self.sessions() as session:

            return _Scope(
                session,
                self.tenant_id
            ).file(file_id)

    def create_file(
        self,
        filename: str,
        size_bytes: int,
        source: BinaryIO,
        storage: StorageBackend
    ) -> FileRecord:

        file_id = str(uuid4())

        key = object_key(
            self.tenant_id,
            file_id,
            1
        )

        stored = False

        try:

            with write_transaction(self.sessions) as session:

                scope = _Scope(
                    session,
                    self.tenant_id
                )

                tenant = scope.tenant()

                existing = session.scalar(
                    scope.select(FileRecord).where(
                        FileRecord.filename == filename
                    )
                )

                if existing is not None:
                    raise APIError(
                        409,
                        "filename_exists",
                        "Filename already exists"
                    )

                if (
                    tenant.used_bytes + size_bytes
                    > tenant.quota_bytes
                ):
                    raise APIError(
                        413,
                        "quota_exceeded",
                        "Upload exceeds tenant storage quota"
                    )

                record = FileRecord(
                    tenant_id=self.tenant_id,
                    id=file_id,
                    filename=filename,
                    size_bytes=size_bytes,
                    version=1
                )

                storage.put(key, source)

                stored = True

                session.add(record)

                tenant.used_bytes += size_bytes

            return record

        except Exception:

            if stored:

                try:
                    storage.delete(key)

                except OSError:
                    logging.getLogger(__name__).exception(
                        "Could not clean up uncommitted object"
                    )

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

            key = object_key(
                self.tenant_id,
                record.id,
                record.version
            )

            tenant.used_bytes -= record.size_bytes

            session.delete(record)

        try:
            storage.delete(key)

        except OSError:
            logging.getLogger(__name__).exception(
                "Could not clean up deleted object"
            )