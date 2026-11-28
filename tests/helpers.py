"""
Shared test helpers for the Moss Tasks API test suite.
Importable from any test module via:  from helpers import ...
"""

import os
import pytest

from src.moss_client import MossResponse


def has_live_credentials() -> bool:
    return bool(os.getenv("MOSS_PROJECT_ID")) and bool(os.getenv("MOSS_PROJECT_KEY"))


requires_live_api = pytest.mark.skipif(
    not has_live_credentials(),
    reason="MOSS_PROJECT_ID and MOSS_PROJECT_KEY must be set for live API tests",
)


def make_response(
    status_code: int = 200,
    body: dict | None = None,
    elapsed: float = 0.05,
) -> MossResponse:
    """Factory for MossResponse objects used in mocks."""
    return MossResponse(
        status_code=status_code,
        headers={"content-type": "application/json"},
        body=body or {},
        elapsed_seconds=elapsed,
    )
