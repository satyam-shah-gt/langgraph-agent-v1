"""Centralised logging configuration.

We want to see exactly what is happening inside LangGraph: which node ran,
how long it took, what the state looked like, and when an interrupt fires.
The format is intentionally compact and grep-friendly.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator

from app.config import settings


_FMT = "%(asctime)s.%(msecs)03d %(levelname)-5s [%(name)s] %(message)s"
_DATEFMT = "%H:%M:%S"


class KeyValueFormatter(logging.Formatter):
    """Pretty key=value formatter. Extra `extra={}` fields are appended as
    `key=value` pairs after the main message, grep-friendly."""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        extras: list[str] = []
        for key, value in record.__dict__.items():
            if key in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "message",
                "asctime", "taskName",
            }:
                continue
            try:
                extras.append(f"{key}={_stringify(value)}")
            except Exception:  # noqa: BLE001
                extras.append(f"{key}=<unrepr>")
        if extras:
            return f"{base}  |  " + " ".join(extras)
        return base


def _stringify(value: Any) -> str:
    if isinstance(value, str):
        return value if len(value) < 200 else value[:197] + "..."
    if isinstance(value, (dict, list)):
        s = json.dumps(value, default=str)
        return s if len(s) < 400 else s[:397] + "..."
    return str(value)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(KeyValueFormatter(_FMT, _DATEFMT))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())

    # Tame chatty libs a bit
    for name in ("httpx", "httpcore", "openai", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


@contextmanager
def timer(logger: logging.Logger, label: str, **fields: Any) -> Iterator[dict[str, Any]]:
    """Log how long a block took and emit start/end events."""
    start = time.perf_counter()
    ctx: dict[str, Any] = {}
    logger.debug("start %s", label, extra=fields)
    try:
        yield ctx
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000
        ctx["elapsed_ms"] = round(elapsed_ms, 2)
        logger.info("done  %s", label, extra={"elapsed_ms": round(elapsed_ms, 2), **fields})


def log_state_diff(
    logger: logging.Logger,
    node: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    """Show which keys in the state changed across a node run."""
    if before is None or after is None:
        return
    changed: dict[str, Any] = {}
    for key, new_val in after.items():
        old_val = before.get(key)
        if old_val != new_val:
            changed[key] = {"old": old_val, "new": new_val}
    if not changed:
        return
    logger.debug("state diff after %s", node, extra={"changes": changed})
