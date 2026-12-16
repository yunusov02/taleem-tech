from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError


class ResourceNotFound(HTTPException):
    def __init__(self, resource: str = "Resource"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found."
        )


# PostgreSQL error codes: https://www.postgresql.org/docs/current/errcodes-appendix.html
_INTEGRITY_ERRORS = {
    "23505": (status.HTTP_409_CONFLICT, "already exists"),
    "23503": (status.HTTP_400_BAD_REQUEST, "refers to an object that does not exist"),
    "23502": (status.HTTP_400_BAD_REQUEST, "is missing a required value"),
}


def integrity_error(resource: str, error: IntegrityError) -> HTTPException:
    """Say what is wrong instead of calling every failure a unique violation."""
    code = getattr(error.orig, "sqlstate", None)
    status_code, message = _INTEGRITY_ERRORS.get(
        code, (status.HTTP_400_BAD_REQUEST, "violates a database rule")
    )
    return HTTPException(status_code=status_code, detail=f"{resource} {message}")
