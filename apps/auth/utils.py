import uuid
import jwt
from datetime import datetime, timedelta, timezone
from apps.settings import settings, jwt_settings, pwd_context


def get_password_hash(password: str) -> str:
    """Hash a plaintext password."""
    return pwd_context.hash(password)
    

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a hashed password."""
    return pwd_context.verify(plain_password, hashed_password)


def hash_token(token: str) -> str:
    """Hash a token (e.g., for password reset or email verification)."""
    return pwd_context.hash(token)


def verify_token(plain_token: str, hashed_token: str) -> bool:
    """Verify a plaintext token against a hashed token."""
    return pwd_context.verify(plain_token, hashed_token)


def create_access_token(user_data: dict, expires_delta: timedelta = None, refresh: bool = False) -> str:
    """Create a JWT access token."""

    expire = (
        datetime.now(timezone.utc) + expires_delta
        if expires_delta
        else datetime.now(timezone.utc) + timedelta(minutes=int(jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES))
    )

    payload = {
        "user": user_data,
        "exp": expire,
        "jti": str(uuid.uuid4()),
        "refresh": refresh
    }

    token = jwt.encode(
        payload=payload,
        key=jwt_settings.SECRET_KEY,
        algorithm=jwt_settings.ALGORITHM
    )

    return token


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            key=jwt_settings.SECRET_KEY,
            algorithms=[jwt_settings.ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        return None


