from datetime import timedelta, datetime, timezone
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from apps.dependencies import SessionDependency
from apps.users.service import UserService
from apps.settings import jwt_settings

from apps.db.redis import add_jti_to_blocklist

from .schemas import UserLoginSchema
from .utils import verify_password, create_access_token
from .dependencies import RefreshTokenBearerDependency, AccessTokenBearerDependency

router = APIRouter()


@router.post("/login")
async def login_users(login_data: UserLoginSchema, session: SessionDependency):
    
    username = login_data.username
    password = login_data.password


    user = await UserService.get_user_by_username(username=username, session=session)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid username or password"
        )
    
    if verify_password(password, user.password_hash):

        access_token = create_access_token(
            user_data={
                "username": username,
                "user_uid": str(user.id)
            }
        )

        refresh_token = create_access_token(
            user_data={
                "username": username,
                    "user_uid": str(user.id)
            },
            expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES),
            refresh=True
        )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "message": "Login successful",
                "access_token": access_token,
                "refresh_token": refresh_token,
                "user": {
                    "username": user.username, 
                    "uid": str(user.id)
                }
            },
        )
    

@router.post("/refresh_token")
async def get_new_access_token(token_details: RefreshTokenBearerDependency):
    exp_timestamp = token_details.get("exp")
    if exp_timestamp is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token missing expiration claim"
        )

    expire_time = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
    if expire_time < datetime.now(tz=timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired refresh token"
        )

    new_access_token = create_access_token(user_data=token_details["user"])

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"access_token": new_access_token}
    )


@router.get("/logout")
async def revoke_token(token_data: AccessTokenBearerDependency):
    jti = token_data["jti"]
    await add_jti_to_blocklist(jti)

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"message": "Logged out successfully"}
    )


