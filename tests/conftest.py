"""
conftest.py – Shared pytest fixtures for the Moss Tasks API test suite.
"""

import os
import pytest

from src.moss_client import MossClient, MossConfig
from unittest.mock import MagicMock


@pytest.fixture
def mock_config() -> MossConfig:
    """Return a MossConfig with fake credentials for unit tests."""
    return MossConfig(
        project_id="test-project-id",
        api_key="test-api-key-00000000",
        base_url="https://inference.moss.dev/v1",
        timeout=10,
        poll_interval=1,
        max_poll_timeout=5,
    )


@pytest.fixture
def mock_client(mock_config: MossConfig) -> MossClient:
    """Return a MossClient whose HTTP transport is mocked out."""
    client = MossClient.__new__(MossClient)
    client.config = mock_config
    client._client = MagicMock()
    return client


@pytest.fixture
def live_client():
    """Return a real MossClient wired to the live API (credential-gated)."""
    if not os.getenv("MOSS_PROJECT_ID") or not os.getenv("MOSS_PROJECT_KEY"):
        pytest.skip("No live credentials")
    return MossClient()
