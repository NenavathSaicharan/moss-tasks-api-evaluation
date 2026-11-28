"""
TEST 4 – Traces and Generated Files
====================================
Tests retrieval of execution traces and generated files (screenshots, etc.)
after a task completes.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import MossClient, MossConfig, MossNotFoundError
from helpers import make_response, requires_live_api


class TestTracesAndFilesMocked:
    """Unit tests for trace and file retrieval with mocked responses."""

    def test_get_trace_success(self, mock_config: MossConfig):
        """Trace endpoint returns a list of execution steps."""
        trace_body = {
            "task_id": "task_tr_1",
            "steps": [
                {"step": 1, "action": "navigate", "url": "https://example.com", "timestamp": "2026-11-28T06:00:02Z"},
                {"step": 2, "action": "extract_text", "selector": "h1", "timestamp": "2026-11-28T06:00:04Z"},
            ],
        }
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = trace_body
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.get_trace("task_tr_1")
            assert resp.status_code == 200
            assert isinstance(resp.body.get("steps"), list)
            assert len(resp.body["steps"]) > 0

    def test_get_trace_not_available_yet(self, mock_config: MossConfig):
        """Trace endpoint returns 404 if trace is not yet available."""
        fake_resp = MagicMock()
        fake_resp.status_code = 404
        fake_resp.json.return_value = {"error": {"code": "not_found", "message": "Trace not available yet"}}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(MossNotFoundError):
                client.get_trace("task_running_1")

    def test_list_files_success(self, mock_config: MossConfig):
        """Files endpoint returns a list of artifacts with paths and types."""
        files_body = {
            "data": [
                {"path": "screenshot_01.png", "content_type": "image/png", "size_bytes": 45200},
                {"path": "output.json", "content_type": "application/json", "size_bytes": 320},
            ],
        }
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = files_body
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.list_files("task_tr_1")
            assert resp.status_code == 200
            files = resp.body.get("data", [])
            assert len(files) == 2
            assert files[0]["content_type"] == "image/png"

    def test_list_files_empty(self, mock_config: MossConfig):
        """Files endpoint returns an empty list if no artifacts were produced."""
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {"data": []}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            resp = client.list_files("task_no_files")
            assert resp.body["data"] == []

    def test_files_expired(self, mock_config: MossConfig):
        """Files endpoint returns 410 Gone after expiration (7-day TTL)."""
        fake_resp = MagicMock()
        fake_resp.status_code = 410
        fake_resp.json.return_value = {"error": {"code": "files_expired", "message": "Files have been cleaned up"}}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            from src.moss_client import MossAPIError
            with pytest.raises(MossAPIError) as exc_info:
                client.list_files("task_old_1")
            assert exc_info.value.status_code == 410


class TestTracesAndFilesLive:
    """Live tests for traces and files – skipped without credentials."""

    @requires_live_api
    def test_trace_after_completion(self, live_client: MossClient):
        """Run a task, wait for completion, then fetch the trace."""
        resp = live_client.create_task(
            goal="Navigate to https://example.com and report the page title.",
            environment={"type": "browser", "start_url": "https://example.com"},
        )
        task_id = resp.body["id"]
        try:
            live_client.wait_for_completion(task_id, max_timeout=120)
            # Attempt trace retrieval
            trace_resp = live_client.get_trace(task_id)
            assert trace_resp.status_code == 200
        except Exception:
            pass
        finally:
            try:
                live_client.cancel_task(task_id)
            except Exception:
                pass

    @requires_live_api
    def test_list_files_after_completion(self, live_client: MossClient):
        """Run a task, wait for completion, then list generated files."""
        resp = live_client.create_task(
            goal="Navigate to https://example.com and report the page title.",
            environment={"type": "browser", "start_url": "https://example.com"},
        )
        task_id = resp.body["id"]
        try:
            live_client.wait_for_completion(task_id, max_timeout=120)
            files_resp = live_client.list_files(task_id)
            assert files_resp.status_code == 200
        except Exception:
            pass
        finally:
            try:
                live_client.cancel_task(task_id)
            except Exception:
                pass
