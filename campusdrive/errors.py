from fastapi import HTTPException


class APIError(HTTPException):

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        headers: dict[str, str] | None = None
    ) -> None:

        super().__init__(
            status_code,
            detail={
                "code": code,
                "message": message
            },
            headers=headers
        )


def unauthorized() -> APIError:
    return APIError(
        401,
        "unauthorized",
        "Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def file_not_found() -> APIError:
    return APIError(
        404,
        "file_not_found",
        "File not found"
    )