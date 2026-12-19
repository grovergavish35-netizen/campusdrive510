import time

from .config import Settings
from .db import SessionFactory

from .models import (
    FileRecord,
    FileVersion,
    RevokedLink
)

from .repository import (
    _Scope,
    write_transaction
)

from .share_tokens import (
    ShareClaims,
    issue_share_token,
    verify_share_token,
    share_gone
)


class ShareRepository:

    def __init__(
        self,
        sessions: SessionFactory,
        tenant_id: str,
        settings: Settings
    ) -> None:

        self.sessions = sessions
        self.tenant_id = tenant_id
        self.settings = settings

    def create(
        self,
        file_id: str,
        version: int,
        expires_in: int,
        *,
        now: int | None = None
    ) -> tuple[str, ShareClaims]:

        with self.sessions() as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            scope.version(
                file_id,
                version
            )

        current_time = (
            int(time.time())
            if now is None
            else now
        )

        token = issue_share_token(
            tenant_id=self.tenant_id,
            file_id=file_id,
            version=version,
            expires_in=expires_in,
            settings=self.settings,
            now=current_time
        )

        claims = verify_share_token(
            token,
            self.tenant_id,
            self.settings,
            now=current_time
        )

        return token, claims

    def redeem(
        self,
        token: str,
        *,
        now: int | None = None
    ) -> tuple[FileRecord, FileVersion]:

        claims = verify_share_token(
            token,
            self.tenant_id,
            self.settings,
            now=now
        )

        with self.sessions() as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            revoked = session.scalar(
                scope.select(RevokedLink).where(
                    RevokedLink.link_id == claims.link_id
                )
            )

            if revoked is not None:
                raise share_gone()

            record = scope.file(
                claims.file_id
            )

            version = scope.version(
                claims.file_id,
                claims.version
            )

            return record, version

    def revoke(
        self,
        token: str,
        *,
        now: int | None = None
    ) -> None:

        claims = verify_share_token(
            token,
            self.tenant_id,
            self.settings,
            now=now
        )

        with write_transaction(self.sessions) as session:

            scope = _Scope(
                session,
                self.tenant_id
            )

            existing = session.scalar(
                scope.select(RevokedLink).where(
                    RevokedLink.link_id == claims.link_id
                )
            )

            if existing is not None:
                return

            scope.version(
                claims.file_id,
                claims.version
            )

            revoked_link = RevokedLink(
                tenant_id=self.tenant_id,
                link_id=claims.link_id,
                expires_at=claims.expires_at
            )

            session.add(revoked_link)