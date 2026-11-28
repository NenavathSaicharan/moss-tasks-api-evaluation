"""
Moss Inference REST API Client
================================
A lightweight, reusable client for the Moss Tasks API that communicates
directly via HTTP (httpx) rather than depending on the official SDK.

This keeps the evaluation self-contained and transparent — every request
and response is logged so reviewers can inspect exact payloads.

Endpoints (base: https://inference.moss.dev/v1):
  POST   /tasks                  – Create a new browser-agent task
  GET    /tasks/{task_id}        – Retrieve task status / details
  POST   /tasks/{task_id}/cancel – Cancel an active or queued task
  GET    /tasks/{task_id}/trace  – Fetch step-by-step execution trace
  GET    /tasks/{task_id}/files  – List generated files / screenshots
  GET    /tasks/{task_id}/files/{path} – Download a specific file

Authentication:
  Authorization: Bearer <MOSS_PROJECT_KEY>
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("moss_client")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "https://inference.moss.dev/v1"
DEFAULT_TIMEOUT = 30  # seconds per HTTP request
DEFAULT_POLL_INTERVAL = 2  # seconds between status polls
DEFAULT_MAX_POLL_TIMEOUT = 300  # seconds total polling budget


@dataclass
class MossConfig:
    """Resolved configuration for the Moss client."""

    project_id: str = ""
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    timeout: int = DEFAULT_TIMEOUT
    poll_interval: int = DEFAULT_POLL_INTERVAL
    max_poll_timeout: int = DEFAULT_MAX_POLL_TIMEOUT

    @classmethod
    def from_env(cls) -> "MossConfig":
        """Build config from environment variables."""
        return cls(
            project_id=os.getenv("MOSS_PROJECT_ID", ""),
            api_key=os.getenv("MOSS_PROJECT_KEY", ""),
            base_url=os.getenv("MOSS_INFERENCE_URL", DEFAULT_BASE_URL).rstrip("/"),
            timeout=int(os.getenv("MOSS_REQUEST_TIMEOUT", str(DEFAULT_TIMEOUT))),
            poll_interval=int(os.getenv("MOSS_POLL_INTERVAL", str(DEFAULT_POLL_INTERVAL))),
            max_poll_timeout=int(os.getenv("MOSS_MAX_POLL_TIMEOUT", str(DEFAULT_MAX_POLL_TIMEOUT))),
        )

    def validate(self) -> list[str]:
        """Return a list of missing-config error messages (empty = OK)."""
        errors: list[str] = []
        if not self.project_id:
            errors.append("MOSS_PROJECT_ID is not set")
        if not self.api_key:
            errors.append("MOSS_PROJECT_KEY is not set")
        return errors


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class MossClientError(Exception):
    """Base error for all Moss client operations."""


class MossAuthError(MossClientError):
    """Authentication / authorization failure (HTTP 401 / 403)."""


class MossNotFoundError(MossClientError):
    """Resource not found (HTTP 404)."""


class MossRateLimitError(MossClientError):
    """Rate-limit hit (HTTP 429)."""


class MossTimeoutError(MossClientError):
    """Polling budget exhausted without reaching a terminal state."""


class MossAPIError(MossClientError):
    """Generic API error wrapper carrying status code and body."""

    def __init__(self, status_code: int, detail: Any = None):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code}: {detail}")


# ---------------------------------------------------------------------------
# Response wrapper
# ---------------------------------------------------------------------------


@dataclass
class MossResponse:
    """Thin wrapper around an HTTP response for uniform logging."""

    status_code: int
    headers: dict[str, str]
    body: Any
    elapsed_seconds: float


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class MossClient:
    """Synchronous HTTP client for the Moss Tasks REST API."""

    TERMINAL_STATUSES = {"completed", "failed", "cancelled"}

    def __init__(self, config: MossConfig | None = None):
        self.config = config or MossConfig.from_env()
        self._client = httpx.Client(
            base_url=self.config.base_url,
            timeout=httpx.Timeout(self.config.timeout),
            headers=self._build_headers(),
        )
        logger.info(
            "MossClient initialised – base_url=%s project_id=%s",
            self.config.base_url,
            self.config.project_id[:8] + "…" if self.config.project_id else "<unset>",
        )

    # -- helpers -------------------------------------------------------------

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        params: dict | None = None,
        extra_headers: dict | None = None,
        raw: bool = False,
    ) -> MossResponse:
        """Execute an HTTP request and return a MossResponse."""
        url = path  # httpx resolves relative to base_url
        log_body = _sanitize(json_body) if json_body else None
        logger.debug("%s %s body=%s params=%s", method, url, log_body, params)

        start = time.monotonic()
        try:
            resp = self._client.request(
                method,
                url,
                json=json_body,
                params=params,
                headers=extra_headers,
            )
        except httpx.TimeoutException as exc:
            raise MossClientError(f"Request timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise MossClientError(f"HTTP transport error: {exc}") from exc

        elapsed = time.monotonic() - start
        body = resp.content if raw else _safe_json(resp)
        moss_resp = MossResponse(
            status_code=resp.status_code,
            headers=dict(resp.headers),
            body=body,
            elapsed_seconds=round(elapsed, 4),
        )
        logger.debug(
            "Response %s (%.3fs) body=%s",
            resp.status_code,
            elapsed,
            _sanitize(body) if isinstance(body, dict) else "<binary>" if raw else body,
        )

        # Map common error codes to typed exceptions
        if resp.status_code == 401 or resp.status_code == 403:
            raise MossAuthError(f"HTTP {resp.status_code}: {body}")
        if resp.status_code == 404:
            raise MossNotFoundError(f"HTTP 404: {body}")
        if resp.status_code == 429:
            raise MossRateLimitError(f"HTTP 429: {body}")
        if resp.status_code >= 400:
            raise MossAPIError(resp.status_code, body)

        return moss_resp

    # -- Tasks API -----------------------------------------------------------

    def create_task(
        self,
        goal: str,
        *,
        environment: dict | None = None,
        output_schema: dict | None = None,
        idempotency_key: str | None = None,
        extra: dict | None = None,
    ) -> MossResponse:
        """POST /tasks – create a new browser-agent task.

        Args:
            goal: Natural-language objective for the agent.
            environment: e.g. {"type": "browser", "start_url": "https://…"}.
            output_schema: JSON Schema for structured output validation.
            idempotency_key: Optional key to prevent duplicate task creation.
            extra: Any additional top-level fields to include in the payload.
        """
        payload: dict[str, Any] = {"goal": goal}
        if environment:
            payload["environment"] = environment
        if output_schema:
            payload["output_schema"] = output_schema
        if extra:
            payload.update(extra)

        headers = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        return self._request(
            "POST",
            "/tasks",
            json_body=payload,
            extra_headers=headers or None,
        )

    def retrieve_task(self, task_id: str) -> MossResponse:
        """GET /tasks/{task_id} – retrieve current task state."""
        return self._request("GET", f"/tasks/{task_id}")

    def cancel_task(self, task_id: str) -> MossResponse:
        """POST /tasks/{task_id}/cancel – cancel a queued or running task."""
        return self._request("POST", f"/tasks/{task_id}/cancel")

    def get_trace(self, task_id: str) -> MossResponse:
        """GET /tasks/{task_id}/trace – execution trace (steps, reasoning)."""
        return self._request("GET", f"/tasks/{task_id}/trace")

    def list_files(self, task_id: str) -> MossResponse:
        """GET /tasks/{task_id}/files – list generated files / screenshots."""
        return self._request("GET", f"/tasks/{task_id}/files")

    def download_file(self, task_id: str, file_path: str) -> MossResponse:
        """GET /tasks/{task_id}/files/{path} – download a task artifact."""
        return self._request(
            "GET",
            f"/tasks/{task_id}/files/{file_path}",
            raw=True,
        )

    # -- Polling convenience -------------------------------------------------

    def wait_for_completion(
        self,
        task_id: str,
        *,
        poll_interval: int | None = None,
        max_timeout: int | None = None,
    ) -> MossResponse:
        """Poll task status until a terminal state or timeout.

        Returns the final MossResponse.
        Raises MossTimeoutError if max_timeout is exceeded.
        """
        interval = poll_interval or self.config.poll_interval
        budget = max_timeout or self.config.max_poll_timeout
        start = time.monotonic()
        last_resp: MossResponse | None = None

        while True:
            last_resp = self.retrieve_task(task_id)
            status = (last_resp.body or {}).get("status", "unknown")
            logger.info("Poll task %s → status=%s (%.1fs elapsed)", task_id, status, time.monotonic() - start)
            if status in self.TERMINAL_STATUSES:
                return last_resp
            if time.monotonic() - start > budget:
                raise MossTimeoutError(
                    f"Task {task_id} did not reach a terminal state within {budget}s "
                    f"(last status: {status})"
                )
            time.sleep(interval)

    # -- Lifecycle -----------------------------------------------------------

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MossClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _safe_json(resp: httpx.Response) -> Any:
    """Try to parse JSON; fall back to raw text."""
    try:
        return resp.json()
    except Exception:
        return resp.text


def _sanitize(data: Any) -> Any:
    """Redact sensitive fields for safe logging."""
    if isinstance(data, dict):
        sanitized = {}
        for k, v in data.items():
            if k.lower() in ("authorization", "api_key", "key", "token", "secret", "password"):
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = _sanitize(v)
        return sanitized
    if isinstance(data, list):
        return [_sanitize(item) for item in data]
    return data
