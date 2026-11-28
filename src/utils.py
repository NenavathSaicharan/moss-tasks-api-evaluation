"""
Utility helpers for the Moss Tasks API evaluation.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def setup_logging(level: int = logging.INFO, log_file: str | None = None) -> None:
    """Configure root and package loggers with a consistent format."""
    fmt = "%(asctime)s │ %(name)-15s │ %(levelname)-7s │ %(message)s"
    datefmt = "%Y-%m-%dT%H:%M:%S"

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, mode="a"))

    logging.basicConfig(level=level, format=fmt, datefmt=datefmt, handlers=handlers, force=True)
    # Quieten noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def sanitize_response(data: Any, *, max_depth: int = 6) -> Any:
    """Deep-copy a response dict, redacting secrets and truncating large blobs."""
    secret_keys = {"authorization", "api_key", "key", "token", "secret", "password", "cookie"}
    if max_depth <= 0:
        return "…<truncated>…"
    if isinstance(data, dict):
        return {
            k: ("***REDACTED***" if k.lower() in secret_keys else sanitize_response(v, max_depth=max_depth - 1))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [sanitize_response(item, max_depth=max_depth - 1) for item in data]
    if isinstance(data, str) and len(data) > 2000:
        return data[:2000] + "…<truncated>"
    return data


def pretty_json(data: Any) -> str:
    """Return indented JSON string."""
    return json.dumps(data, indent=2, default=str)


def utcnow_iso() -> str:
    """Return current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def ensure_dir(path: str | Path) -> Path:
    """Create directory (and parents) if needed; return the Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
