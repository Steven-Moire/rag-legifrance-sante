"""Tests for the base schemas and dependency re-exports shipped by this template.

Both files are pure scaffolding (no branching logic) meant to be copied/adapted
per project — these tests exist to keep them at their documented behavior, not
to pad coverage.
"""

from src.schemas.base import ErrorDetail, ErrorResponse, SuccessResponse


def test_success_response_defaults():
    resp = SuccessResponse()
    assert resp.success is True
    assert resp.message == ""


def test_success_response_custom_message():
    resp = SuccessResponse(message="created")
    assert resp.success is True
    assert resp.message == "created"


def test_error_response_defaults():
    resp = ErrorResponse()
    assert resp.success is False
    assert resp.errors == []


def test_error_response_with_details():
    resp = ErrorResponse(errors=[ErrorDetail(field="email", message="invalid format")])
    assert resp.success is False
    assert resp.errors[0].field == "email"
    assert resp.errors[0].message == "invalid format"


def test_dependencies_reexports_get_db():
    """src.api.dependencies re-exports get_db so routes only need one import."""
    from src.api.dependencies import get_db
    from src.core.database import get_db as get_db_original

    assert get_db is get_db_original
