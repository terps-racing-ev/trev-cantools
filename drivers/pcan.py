"""Send and receive extended CAN frames through a PEAK PCAN adapter."""

import time
from contextlib import contextmanager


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
    try:
        bus = can.Bus(interface="pcan", channel=channel, bitrate=bitrate)
    except Exception as exc:
        raise CanError(f"Could not open PCAN channel {channel!r}: {exc}") from exc
    try:
        yield bus
    finally:
        bus.shutdown()


def send_frame(bus, arbitration_id: int, payload: bytes) -> None:
    can = _load_can_module()
    message = can.Message(
        arbitration_id=arbitration_id,
        is_extended_id=True,
        data=payload,
    )
    try:
        bus.send(message, timeout=1.0)
    except Exception as exc:
        raise CanError(f"CAN transmit failed: {exc}") from exc


def receive_reply(bus, expected_id: int, timeout: float) -> bytes:
    """Return the payload of the next matching extended CAN frame."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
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
        if message.is_extended_id and message.arbitration_id == expected_id:
            return bytes(message.data)
