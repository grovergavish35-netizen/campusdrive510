from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, BinaryIO
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Path,
    Request,
    Response,
    UploadFile
)

from fastapi.exceptions import RequestValidationError

from fastapi.responses import (
    JSONResponse,
    StreamingResponse
)

from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer
)

from starlette.exceptions import (
    HTTPException as StarletteHTTPException
)

from .config import Settings
from .db import create_database, initialize_database
from .errors import APIError, unauthorized
from .models import Role

from .repository import (
    TenantDirectory,
    TenantRepository,
    backfill_versions
)

from .schemas import (
    FileOut,
    LoginRequest,
    TenantCreate,
    TenantCreated,
    TenantOut,
    TokenOut,
    UserCreate,
    UserOut,
    VersionOut,
    ShareCreate,
    ShareOut,
    validate_filename
)

from .security import (
    Principal,
    decode_token,
    hash_password,
    issue_token,
    verify_password
)

from .storage import (
    LocalDiskBackend,
    StorageBackend,
    object_key
)

from .share_repository import ShareRepository


DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$"
    "aZrkTV1o0uX+P2GF4dZt2w$"
    "dyFTKggPwpOVfL/QFWnZy2t2RrxJ4ZJAOvLHC356K04"
)

VersionNumber = Annotated[int, Path(ge=1)]

ShareToken = Annotated[
    str,
    Path(min_length=1, max_length=2048)
]


def _chunks(stream: BinaryIO) -> Iterator[bytes]:

    with stream:
        while chunk := stream.read(1024 * 1024):
            yield chunk


def _download(
    storage: StorageBackend,
    tenant_id: str,
    file_id: str,
    version: int,
    filename: str,
    size_bytes: int
) -> StreamingResponse:

    stream = storage.get(
        object_key(
            tenant_id,
            file_id,
            version
        )
    )

    return StreamingResponse(
        _chunks(stream),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition":
                "attachment; filename*=UTF-8''"
                + quote(filename, safe=""),

            "Content-Length": str(size_bytes),

            "Cache-Control": "private, no-store",

            "X-Content-Type-Options": "nosniff"
        }
    )


def create_app(
    settings: Settings | None = None,
    storage: StorageBackend | None = None
) -> FastAPI:

    config = settings or Settings.from_env()

    backend = (
        storage
        if storage is not None
        else LocalDiskBackend(config.storage_dir)
    )

    engine, sessions = create_database(
        config.database_url
    )

    directory = TenantDirectory(sessions)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:

        try:
            initialize_database(engine)
            backfill_versions(sessions)
            yield

        finally:
            engine.dispose()

    app = FastAPI(
        title="CampusDrive",
        version="0.2.0",
        lifespan=lifespan
    )

    api = APIRouter(prefix="/api/v1")

    bearer = HTTPBearer(auto_error=False)

    # Error handling

    @app.exception_handler(StarletteHTTPException)
    async def http_error(
        _: Request,
        exc: StarletteHTTPException
    ) -> JSONResponse:

        error = (
            exc.detail
            if isinstance(exc, APIError)
            else {
                "code": "http_error",
                "message": str(exc.detail)
            }
        )

        return JSONResponse(
            {"error": error},
            status_code=exc.status_code,
            headers=exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        _: Request,
        exc: RequestValidationError
    ) -> JSONResponse:

        fields = [
            {
                "field": ".".join(
                    map(str, item["loc"])
                ),
                "message": item["msg"]
            }
            for item in exc.errors()
        ]

        return JSONResponse(
            {
                "error": {
                    "code": "validation_error",
                    "message": "Invalid request",
                    "fields": fields
                }
            },
            status_code=422
        )

    @app.exception_handler(OSError)
    async def storage_error(
        _: Request,
        exc: OSError
    ) -> JSONResponse:

        return JSONResponse(
            {
                "error": {
                    "code": "storage_unavailable",
                    "message": "Storage unavailable"
                }
            },
            status_code=503
        )

    # Authentication dependencies

    def principal(
        credentials: HTTPAuthorizationCredentials | None
        = Depends(bearer)
    ) -> Principal:

        if credentials is None:
            raise unauthorized()

        return decode_token(
            credentials.credentials,
            config
        )

    def repository(
        identity: Principal = Depends(principal)
    ) -> TenantRepository:

        return TenantRepository(
            sessions,
            identity.tenant_id
        )

    def share_repository(
        identity: Principal = Depends(principal)
    ) -> ShareRepository:

        return ShareRepository(
            sessions,
            identity.tenant_id,
            config
        )

    def admin(
        identity: Principal = Depends(principal)
    ) -> Principal:

        if identity.role != Role.ADMIN:
            raise APIError(
                403,
                "forbidden",
                "Admin role required"
            )

        return identity

    # Tenant registration

    @api.post(
        "/tenants",
        response_model=TenantCreated,
        status_code=201
    )
    def register_tenant(
        body: TenantCreate
    ) -> TenantCreated:

        tenant, user = directory.register(
            body.slug,
            body.name,
            body.plan.value,
            body.admin.email,
            hash_password(body.admin.password)
        )

        return TenantCreated(
            tenant=TenantOut.model_validate(tenant),
            admin=UserOut.model_validate(user)
        )

    # Authentication

    @api.post(
        "/auth/token",
        response_model=TokenOut
    )
    def login(body: LoginRequest) -> TokenOut:

        tenant_id = directory.find_id(
            body.tenant_slug
        )

        user = (
            TenantRepository(
                sessions,
                tenant_id
            ).login_user(
                body.email,
                config.login_limit,
                config.login_window_seconds
            )
            if tenant_id
            else None
        )

        valid = verify_password(
            body.password,
            user.password_hash if user else DUMMY_HASH
        )

        if user is None or not valid:
            raise unauthorized()

        return TokenOut(
            access_token=issue_token(user, config),
            expires_in=config.token_ttl_seconds
        )

    @api.get(
        "/tenants/me",
        response_model=TenantOut
    )
    def current_tenant(
        repo: TenantRepository = Depends(repository)
    ) -> TenantOut:

        return TenantOut.model_validate(
            repo.tenant()
        )

    # User management

    @api.post(
        "/users",
        response_model=UserOut,
        status_code=201,
        dependencies=[Depends(admin)]
    )
    def create_user(
        body: UserCreate,
        repo: TenantRepository = Depends(repository)
    ) -> UserOut:

        return UserOut.model_validate(
            repo.create_user(
                body.email,
                hash_password(body.password),
                body.role
            )
        )

    # Upload or create a new version

    @api.post(
        "/files",
        response_model=FileOut,
        status_code=201
    )
    def upload_file(
        file: Annotated[UploadFile, File()],
        repo: TenantRepository = Depends(repository)
    ) -> FileOut:

        try:
            filename = validate_filename(
                file.filename
            )

        except ValueError as exc:

            raise APIError(
                422,
                "invalid_filename",
                str(exc)
            ) from None

        size = file.file.seek(0, 2)

        file.file.seek(0)

        return FileOut.model_validate(
            repo.upload_version(
                filename,
                size,
                file.file,
                backend
            )
        )

    # List files

    @api.get(
        "/files",
        response_model=list[FileOut]
    )
    def list_files(
        repo: TenantRepository = Depends(repository)
    ) -> list[FileOut]:

        return [
            FileOut.model_validate(record)
            for record in repo.list_files()
        ]

    # File metadata

    @api.get(
        "/files/{file_id}",
        response_model=FileOut
    )
    def get_file(
        file_id: UUID,
        repo: TenantRepository = Depends(repository)
    ) -> FileOut:

        return FileOut.model_validate(
            repo.get_file(str(file_id))
        )

    # Latest version download

    @api.get(
        "/files/{file_id}/content",
        response_class=StreamingResponse
    )
    def download_file(
        file_id: UUID,
        repo: TenantRepository = Depends(repository)
    ) -> StreamingResponse:

        record = repo.get_file(str(file_id))

        return _download(
            backend,
            record.tenant_id,
            record.id,
            record.version,
            record.filename,
            record.size_bytes
        )

    # Delete file and all versions

    @api.delete(
        "/files/{file_id}",
        status_code=204
    )
    def delete_file(
        file_id: UUID,
        repo: TenantRepository = Depends(repository)
    ) -> Response:

        repo.delete_file(
            str(file_id),
            backend
        )

        return Response(status_code=204)

    # Stage 2: Version history

    @api.get(
        "/files/{file_id}/versions",
        response_model=list[VersionOut]
    )
    def list_versions(
        file_id: UUID,
        repo: TenantRepository = Depends(repository)
    ) -> list[VersionOut]:

        return [
            VersionOut.model_validate(record)
            for record in repo.list_versions(str(file_id))
        ]

    # Download specific version

    @api.get(
        "/files/{file_id}/versions/{version}/content",
        response_class=StreamingResponse
    )
    def download_version(
        file_id: UUID,
        version: VersionNumber,
        repo: TenantRepository = Depends(repository)
    ) -> StreamingResponse:

        record = repo.get_file(str(file_id))

        version_record = repo.get_version(
            str(file_id),
            version
        )

        return _download(
            backend,
            version_record.tenant_id,
            version_record.file_id,
            version_record.version,
            record.filename,
            version_record.size_bytes
        )

    # Restore old version

    @api.post(
        "/files/{file_id}/versions/{version}/restore",
        response_model=FileOut,
        status_code=201
    )
    def restore_version(
        file_id: UUID,
        version: VersionNumber,
        repo: TenantRepository = Depends(repository)
    ) -> FileOut:

        return FileOut.model_validate(
            repo.restore_version(
                str(file_id),
                version,
                backend
            )
        )

    # Create share link

    @api.post(
        "/files/{file_id}/versions/{version}/share-links",
        response_model=ShareOut,
        status_code=201
    )
    def create_share_link(
        file_id: UUID,
        version: VersionNumber,
        body: ShareCreate,
        repo: ShareRepository = Depends(share_repository)
    ) -> ShareOut:

        token, claims = repo.create(
            str(file_id),
            version,
            body.expires_in
        )

        return ShareOut(
            link_id=claims.link_id,
            file_id=claims.file_id,
            version=claims.version,
            token=token,
            expires_at=claims.expires_at,
            download_url=(
                f"/api/v1/share-links/{token}/content"
            )
        )

    # Redeem share link

    @api.get(
        "/share-links/{token}/content",
        response_class=StreamingResponse
    )
    def redeem_share_link(
        token: ShareToken,
        repo: ShareRepository = Depends(share_repository)
    ) -> StreamingResponse:

        record, version = repo.redeem(token)

        return _download(
            backend,
            version.tenant_id,
            version.file_id,
            version.version,
            record.filename,
            version.size_bytes
        )

    # Revoke share link

    @api.delete(
        "/share-links/{token}",
        status_code=204
    )
    def revoke_share_link(
        token: ShareToken,
        repo: ShareRepository = Depends(share_repository)
    ) -> Response:

        repo.revoke(token)

        return Response(status_code=204)

    app.include_router(api)

    return app