"""Send and receive extended CAN frames through a PEAK PCAN adapter."""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager


LOG = logging.getLogger("trev_cantools.pcan")


class CanError(Exception):
    """A PCAN connection or frame I/O error."""


class ReplyTimeout(CanError):
    """No matching CAN reply arrived before the deadline."""


def _load_can_module():
    try:
        import can
    except ImportError as exc:
        raise CanError(
            "python-can is missing; install it with "
            "python -m pip install -r requirements.txt"
        ) from exc
    return can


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


def send_frame(bus, arbitration_id: int, payload: bytes) -> None:
    can = _load_can_module()
    message = can.Message(
        arbitration_id=arbitration_id,
        is_extended_id=True,
        data=payload,
    )
    LOG.debug("TX request id=0x%08X dlc=%d", arbitration_id, len(payload))
    try:
        bus.send(message, timeout=1.0)
    except Exception as exc:
        raise CanError(f"CAN transmit failed: {exc}") from exc


def receive_reply(bus, expected_id: int, timeout: float, *,
                  expected_length: int | None = None) -> bytes:
    """Return a matching extended frame, optionally requiring a classic data frame and exact DLC."""
    LOG.debug("Waiting for RX id=0x%08X timeout=%gs", expected_id, timeout)
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            LOG.debug("RX timeout id=0x%08X", expected_id)
            raise ReplyTimeout(
                f"Timed out waiting for reply on extended ID 0x{expected_id:08X}. "
                "Check the CAN bitrate and wiring."
            )
        try:
            message = bus.recv(timeout=remaining)
        except Exception as exc:
            raise CanError(f"CAN receive failed: {exc}") from exc
        if message is None:
            continue
        if LOG.isEnabledFor(logging.DEBUG) and (
            message.is_error_frame or
            (message.is_extended_id and message.arbitration_id == expected_id)
        ):
            LOG.debug("RX frame %s", message)
        if not message.is_extended_id or message.arbitration_id != expected_id:
            continue
        if expected_length is not None and (
            message.is_remote_frame or message.is_error_frame or message.is_fd
            or message.dlc != expected_length or len(message.data) != expected_length
        ):
            continue
        return bytes(message.data)
