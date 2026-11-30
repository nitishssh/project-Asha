"""Shared CAP6 error builder for domain services."""

from fastapi import HTTPException


def cap6_error(
    status_code: int,
    error: str,
    detail: str,
    fix: str,
    recovery: str,
) -> HTTPException:
    """Build an HTTPException with the standard CAP6 recovery envelope."""
    return HTTPException(
        status_code=status_code,
        detail={
            "error": error,
            "detail": detail,
            "fix": fix,
            "recovery": recovery,
        },
    )
