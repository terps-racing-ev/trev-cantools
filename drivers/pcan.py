"""Open PEAK PCAN channels through python-can."""

from __future__ import annotations

import logging
from contextlib import contextmanager

# Re-exported so existing `from drivers.pcan import ...` callers keep working.
from .common import Adapter, CanError, ReplyTimeout, _load_can_module, receive_reply, send_frame


__all__ = [
    "CanError", "DEFAULT_CHANNEL", "ReplyTimeout", "detect_adapters",
    "open_bus", "receive_reply", "send_frame",
]

LOG = logging.getLogger("trev_cantools.pcan")
DEFAULT_CHANNEL = "PCAN_USBBUS1"


def detect_adapters() -> list[Adapter]:
    """Return attached PCAN channels, or an empty list if PCAN-Basic is unavailable."""
    can = _load_can_module()
    try:
        configs = can.detect_available_configs("pcan")
        adapters = [
            Adapter("pcan", str(config["channel"]), str(config.get("device_name", "")))
            for config in configs
            if config.get("channel")
        ]
    except Exception as exc:
        LOG.debug("PCAN detection failed: %s", exc)
        return []
    LOG.debug("Detected PCAN channels: %s", [adapter.channel for adapter in adapters])
    return adapters


@contextmanager
def open_bus(channel: str, bitrate: int):
    """Open a PCAN channel and always shut it down on exit."""
    can = _load_can_module()
    LOG.debug("Opening PCAN channel=%s bitrate=%d", channel, bitrate)
    try:
        bus = can.Bus(interface="pcan", channel=channel, bitrate=bitrate)
    except Exception as exc:
        raise CanError(f"Could not open PCAN channel {channel!r}: {exc}") from exc
    try:
        yield bus
    finally:
        LOG.debug("Shutting down PCAN channel=%s", channel)
        bus.shutdown()
