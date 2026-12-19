import os

from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp

from .main import create_app as create_backend


def create_app() -> ASGIApp:

    app = create_backend()

    frontend_url = os.environ[
        "CAMPUSDRIVE_FRONTEND_URL"
    ].rstrip("/")

    return CORSMiddleware(
        app=app,
        allow_origins=[frontend_url],
        allow_credentials=False,
        allow_methods=[
            "GET",
            "POST",
            "DELETE",
            "OPTIONS",
        ],
        allow_headers=[
            "Authorization",
            "Content-Type",
        ],
    )