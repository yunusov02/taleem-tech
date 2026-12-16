import logging
import time
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware

#starlette
from starlette.middleware.sessions import SessionMiddleware
from .settings import jwt_settings, settings

"""To see only Log info """
# logger = logging.getLogger("uvicorn.access")
# logger.disabled = True


def register_middleware(app: FastAPI):

    @app.middleware("http")
    async def custom_logging(request: Request, call_next):
        start_time = time.time()

        response = await call_next(request)
        
        processing_time = time.time() - start_time

        message = f"{request.client.host}:{request.client.port} - {request.method} - {request.url.path} - {response.status_code} completed after {processing_time}s"

        print(message)
        return response

    # No CORS: the frontend and the API share one origin (tizm.qtest.uz).

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)

    app.add_middleware(
        SessionMiddleware,
        secret_key=jwt_settings.SECRET_KEY,
        https_only=settings.COOKIE_SECURE,
    )
