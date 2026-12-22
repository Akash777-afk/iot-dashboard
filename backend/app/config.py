from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "iot_dashboard"
    db_user: str = "postgres"
    db_password: str = ""

    # A full SQLAlchemy URL; when set it wins over the DB_* fields.
    database_url: str | None = None

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Signs login tokens. Must be long and random, and stay the same across restarts or every
    # signed-in user is logged out. Generate one with:
    #   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str | None = None
    jwt_expire_minutes: int = 8 * 60

    def sqlalchemy_url(self, database: str | None = None) -> URL | str:
        if self.database_url:
            url = self.database_url.strip()
            # Hosted providers (Neon, Render, Supabase...) hand out postgres:// or postgresql://
            # links; point those at the psycopg 3 driver we install.
            for prefix in ("postgres://", "postgresql://"):
                if url.startswith(prefix):
                    return "postgresql+psycopg://" + url[len(prefix):]
            return url
        # URL.create escapes special characters in the password for us.
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password or None,
            host=self.db_host,
            port=self.db_port,
            database=database or self.db_name,
        )


settings = Settings()
