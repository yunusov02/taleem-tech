import time

from fastapi import FastAPI, Request

from .brand.hosts import KnownHosts
from .settings import settings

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

    # No CORS: the frontend and the API share one origin, also on the own address of a
    # centre.

    app.add_middleware(KnownHosts, ours=settings.ALLOWED_HOSTS)
