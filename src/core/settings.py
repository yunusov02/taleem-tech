import os
import urllib.parse
from pathlib import Path
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=os.path.join(BASE_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DB_USER: str
    DB_PASSWORD: str
    DB_HOST: str
    DB_PORT: str
    DB_NAME: str
    REDIS_HOST: str
    REDIS_PORT: int

    ADMIN_USERNAME: str
    ADMIN_PASSWORD: str

    @property
    def database_url(self):
        password = urllib.parse.quote_plus(self.DB_PASSWORD)

        return (
            f"postgresql+asyncpg://{self.DB_USER}:{password}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    @property
    def redis_url(self):
        # redis://localhost:6173
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}"


class JWTSettings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=os.path.join(BASE_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRES_MINUTES: int = 60 * 8  # 8 hours

    # to generate a secure secret key
    # openssl rand -hex 32
    # make sure to set this in your .env file

    SECRET_KEY: str

    # For revoke tokens
    REDIS_HOST: str
    REDIS_PORT: str


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")


settings = Settings()
jwt_settings = JWTSettings()
