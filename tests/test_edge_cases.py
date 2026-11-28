"""
TEST 7 – Edge Cases
====================
Tests boundary conditions: short timeouts, malformed inputs, repeated
requests, and idempotency behaviour.
"""

import time
import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import (
    MossClient,
    MossConfig,
    MossTimeoutError,
    MossAPIError,
    MossClientError,
)
from helpers import requires_live_api


class TestEdgeCasesMocked:
    """Mocked edge-case tests."""

    def test_poll_with_zero_budget(self, mock_config):
        """Polling with max_timeout=0 raises MossTimeoutError immediately."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "t_edge_1", "status": "running"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossTimeoutError):
                client.wait_for_completion("t_edge_1", max_timeout=0, poll_interval=1)

    def test_empty_response_body_handled(self, mock_config):
        """Client handles a response with an empty / unparseable body."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.side_effect = ValueError("No JSON")
        fake_resp.text = ""
        fake_resp.headers = {"content-type": "text/plain"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.retrieve_task("t_edge_2")
            # Should not crash; body falls back to text
            assert resp.status_code == 200

    def test_very_long_goal_accepted(self, mock_config):
        """A goal string of 5 000 characters should be sent without truncation."""
        long_goal = "A" * 5000
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "t_long", "status": "queued"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.create_task(goal=long_goal)
            call_args = instance.request.call_args
            sent_json = call_args.kwargs.get("json", {})
            assert len(sent_json["goal"]) == 5000

    def test_special_characters_in_goal(self, mock_config):
        """Goals with unicode, quotes, and newlines are sent correctly."""
        goal = 'Find "café" ☕ prices\non this page:\nhttps://example.com/日本語'
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"id": "t_unicode", "status": "queued"}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.create_task(goal=goal)
            call_args = instance.request.call_args
            assert call_args.kwargs["json"]["goal"] == goal

    def test_sanitize_redacts_secrets(self):
        """The _sanitize utility redacts sensitive keys."""
        from src.moss_client import _sanitize

        data = {
            "Authorization": "Bearer sk-1234",
            "goal": "test",
            "nested": {"api_key": "secret123", "value": 42},
        }
        sanitized = _sanitize(data)
        assert sanitized["Authorization"] == "***REDACTED***"
        assert sanitized["nested"]["api_key"] == "***REDACTED***"
        assert sanitized["goal"] == "test"
        assert sanitized["nested"]["value"] == 42


class TestEdgeCasesLive:
    """Live edge-case tests – skipped without credentials."""

    @requires_live_api
    def test_malformed_environment_rejected(self, live_client):
        """An invalid environment type should be rejected by the API."""
        with pytest.raises((MossAPIError, MossClientError)):
            live_client.create_task(
                goal="test",
                environment={"type": "invalid_nonexistent_runner"},
            )

    @requires_live_api
    def test_idempotency_key_returns_same_task(self, live_client):
        """Two create calls with the same idempotency key return the same task ID."""
        key = f"eval-idem-{int(time.time())}"
        resp1 = live_client.create_task(
            goal="Idempotency test – navigate to https://example.com",
            environment={"type": "browser", "start_url": "https://example.com"},
            idempotency_key=key,
        )
        resp2 = live_client.create_task(
            goal="Idempotency test – navigate to https://example.com",
            environment={"type": "browser", "start_url": "https://example.com"},
            idempotency_key=key,
        )
        assert resp1.body["id"] == resp2.body["id"]
        # Clean up
        try:
            live_client.cancel_task(resp1.body["id"])
        except Exception:
            pass
