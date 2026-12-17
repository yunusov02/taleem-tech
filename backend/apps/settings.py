import urllib.parse
import uuid
from pathlib import Path

from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from pydantic_settings import BaseSettings, SettingsConfigDict

# In the root of the repository: the backend, the backup and the alerts read it.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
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

    ALLOWED_HOSTS: list[str] = ["localhost", "127.0.0.1", "tizm.qtest.uz"]

    # The centre whose leads are the applications from the landing page: the team of
    # Tizm works in Tizm too. Empty: the form is closed.
    APPLICATIONS_CENTRE_ID: uuid.UUID | None = None

    # Cookies are sent over HTTPS only. Browsers treat http://localhost as secure
    # too, so this rarely needs to be turned off in development.
    COOKIE_SECURE: bool = True

    # Where people open Tizm: for links in messages.
    PUBLIC_URL: str = "https://tizm.qtest.uz"

    # The bot that writes to parents and staff (@BotFather). Empty: no Telegram.
    TELEGRAM_BOT_TOKEN: str | None = None
    TELEGRAM_BOT_NAME: str | None = None  # without @

    # SMS through eskiz.uz, for people who are not in Telegram. Empty: no SMS.
    ESKIZ_EMAIL: str | None = None
    ESKIZ_PASSWORD: str | None = None
    ESKIZ_SENDER: str = "4546"

    # Signs notifications of the browser: scripts/push_key.py. Empty: no notifications.
    PUSH_PRIVATE_KEY: str | None = None

    # The assistant (apps/assistant): a key of the Claude API. Empty: no chat, but other
    # programs can still be connected.
    ANTHROPIC_API_KEY: str | None = None
    ASSISTANT_MODEL: str = "claude-opus-5-5"
    # We pay for the answers: so many questions a month for one centre.
    ASSISTANT_QUESTIONS: int = 300

    # Our own telephone exchange (infra/asterisk). Empty: only OnlinePBX can be connected.
    PHONE_URL: str | None = None  # inside: http://127.0.0.1:8088
    PHONE_PASSWORD: str | None = None
    # How a telephone on a desk finds it. Empty: staff answer only in the browser.
    PHONE_ADDRESS: str | None = None
    # For tests: an operator may be inside of our network.
    PHONE_INNER_OPERATORS: bool = False

    # Where unexpected errors are sent. Empty: only to the log.
    SENTRY_DSN: str | None = None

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
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRES_MINUTES: int = 60 * 8  # 8 hours

    # to generate a secure secret key
    # openssl rand -hex 32
    # make sure to set this in your .env file

    SECRET_KEY: str


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


settings = Settings()
jwt_settings = JWTSettings()
