"""Shared logging helpers for agent nodes."""
from __future__ import annotations

import logging
from typing import Any


def log_node_io(
    logger: logging.Logger,
    node: str,
    payload: dict[str, Any],
) -> None:
    """Pretty-print a node's input/output for local inspection."""
    extras = {f"{k}": v for k, v in payload.items()}
    logger.info(f"node={node} done", extra=extras)
