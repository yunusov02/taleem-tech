from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError


def not_found(resource: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{resource} not found")


def bad_request(message: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, message)


def conflict(message: str) -> HTTPException:
    """The request is fine, but the current state does not allow it."""
    return HTTPException(status.HTTP_409_CONFLICT, message)


def forbidden(message: str = "You are not allowed to do this") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


# PostgreSQL error codes: https://www.postgresql.org/docs/current/errcodes-appendix.html
_INTEGRITY_ERRORS = {
    "23505": (status.HTTP_409_CONFLICT, "Already exists"),
    "23503": (status.HTTP_400_BAD_REQUEST, "Refers to an object that does not exist"),
    "23502": (status.HTTP_400_BAD_REQUEST, "A required value is missing"),
    "23514": (status.HTTP_400_BAD_REQUEST, "A value is out of range"),
}


def integrity_error(error: IntegrityError) -> HTTPException:
    """Say what is wrong instead of calling every failure a unique violation."""
    cause = getattr(error.orig, "__cause__", None)
    status_code, message = _INTEGRITY_ERRORS.get(
        getattr(error.orig, "sqlstate", None),
        (status.HTTP_400_BAD_REQUEST, "A database rule was broken"),
    )
    rule = getattr(cause, "constraint_name", None) or getattr(
        cause, "column_name", None
    )
    return HTTPException(status_code, f"{message} ({rule})" if rule else message)
