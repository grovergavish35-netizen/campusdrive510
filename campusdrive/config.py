from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True, slots=True)
class Settings:
    jwt_secret: str
    database_url: str = "sqlite:///./data/campusdrive.db"
    storage_dir: Path = Path("./data/objects")
    token_ttl_seconds: int = 3600
    login_limit: int = 60
    login_window_seconds: int = 60

    def __post_init__(self) -> None:
        if len(self.jwt_secret.encode()) < 32:
            raise ValueError("JWT secret must contain at least 32 bytes")

        if min(
            self.token_ttl_seconds,
            self.login_limit,
            self.login_window_seconds
        ) <= 0:
            raise ValueError("Configuration values must be positive")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            jwt_secret=os.environ["CAMPUSDRIVE_JWT_SECRET"],
            database_url=os.getenv(
                "CAMPUSDRIVE_DATABASE_URL",
                "sqlite:///./data/campusdrive.db"
            ),
            storage_dir=Path(
                os.getenv(
                    "CAMPUSDRIVE_STORAGE_DIR",
                    "./data/objects"
                )
            ),
            token_ttl_seconds=int(
                os.getenv("CAMPUSDRIVE_TOKEN_TTL_SECONDS", "3600")
            ),
            login_limit=int(
                os.getenv("CAMPUSDRIVE_LOGIN_LIMIT", "60")
            ),
            login_window_seconds=int(
                os.getenv("CAMPUSDRIVE_LOGIN_WINDOW_SECONDS", "60")
            ),
        )